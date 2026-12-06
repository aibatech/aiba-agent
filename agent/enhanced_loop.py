from __future__ import annotations

import uuid
from contextvars import ContextVar

from agent.conversation_store import ConversationStore, default_conversation_id
from agent.conversation_review import ConversationReviewer
from agent.loop import AgentLoop as BaseAgentLoop
from memory.learner import AutoLearner


class AgentLoop(BaseAgentLoop):
    """Production-facing AgentLoop with durable dialogue continuity and learning.

    The original runtime treated every handled message as an isolated task. That
    made AIBA look capable in single-turn tests while feeling forgetful in a real
    Linux/Telegram conversation. This subclass keeps the proven tool/security
    runtime and adds a bounded persistent conversation context plus conservative
    automatic durable learning.
    """

    def __init__(self, *args, **kwargs):
        requested_start = kwargs.pop("start_worker", True)
        # Prevent a background job from calling the overridden handle() before
        # the new conversation/learning stores exist.
        super().__init__(*args, start_worker=False, **kwargs)
        self._outcome: ContextVar[dict | None] = ContextVar("task_outcome", default=None)
        self.worker.handlers["agent_task"] = self._run_background
        self.conversations = ConversationStore(self.settings.data_dir / "conversations.db")
        self.learner = AutoLearner(self.vault)
        self.conversation_reviewer = ConversationReviewer(self.settings.vault_dir / "conversation_reviews")
        self._cli_conversation_id = default_conversation_id("default")
        if requested_start and self.settings.worker_enabled:
            self._start_supervision()
            self.worker.start();self.scheduler_runner.start();self.update_checker.start()

    def handle_result(self, text, **kwargs):
        self._outcome.set(None)
        answer = self.handle(text, **kwargs)
        return self._outcome.get() or {'status': 'complete', 'result': answer}

    def _run_background(self, payload):
        with self.approvals.request_scope(principal=payload.get('user_id') or 'default'):
            result = self.handle_result(payload['prompt'], propose_skill=False,
                                        task_type=payload.get('task_type'), manual_model_id=payload.get('manual_model_id'),
                                        user_id=payload.get('user_id'))
        if result['status'] != 'complete':
            raise RuntimeError('Background task did not complete; inspect task status')
        return result

    @staticmethod
    def _history_context(history: list[dict[str, str]]) -> str:
        if not history:
            return ""
        lines = ["Recent conversation (use this for continuity; do not repeat it back unless useful):"]
        for item in history:
            who = "User" if item.get("role") == "user" else "AIBA"
            lines.append(f"{who}: {item.get('content', '')}")
        return "\n".join(lines)

    def handle(self, text, propose_skill=True, task_type=None, manual_model_id=None,
               user_id=None, onboard=False, conversation_id=None):
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Task prompt cannot be empty")
        if len(text) > 100_000:
            raise ValueError("Task prompt exceeds 100,000 characters")
        if onboard and user_id:
            intercepted = self.personal.intercept(user_id, text)
            if intercepted is not None:
                return intercepted

        user_key = user_id or "default"
        cid = self.conversations.ensure(user_key, conversation_id)
        history = self.conversations.recent(user_key, cid, limit=28, char_budget=18000)

        with self._run_lock:
            token = self._user_context.set(user_key)
            try:
                return self._handle_with_continuity(
                    text.strip(), propose_skill, task_type, manual_model_id,
                    user_id, cid, history,
                )
            finally:
                self._user_context.reset(token)

    def _handle_with_continuity(self, text, propose_skill=True, task_type=None,
                                manual_model_id=None, user_id=None,
                                conversation_id: str | None = None,
                                history: list[dict[str, str]] | None = None):
        from reasoning.protocol import VisibleReasoning

        # ``handle`` always resolves/creates the conversation before entering
        # this method. Keep that invariant explicit so persistence, learning,
        # events and type-checking all agree that the ID is concrete here.
        if conversation_id is None:
            raise ValueError("A resolved conversation_id is required")
        cid = conversation_id

        task_id = self.tasks.create(text, owner=user_id or "default")
        execution_token = self.tasks.execution_token(task_id)
        self.events.publish("task_started", task_id=task_id)
        user_key = user_id or "default"
        self._current_user = user_key
        engine_scope = self._memory_scope(user_id)
        try:
            if getattr(self.engine, "retrieval", None) is not None:
                self.engine.retrieval.scope = engine_scope
        except Exception:
            pass

        sid = None
        try:
            sid = self.sessions.open_session(user_key, title=(text[:120] or ""), kind="turn")
        except Exception:
            pass

        personal_context = self.personal.prompt_context(user_id)
        continuity = self._history_context(history or [])
        prompt_context = "\n\n".join(x for x in (personal_context, continuity) if x)

        self.conversations.append(user_key, cid, "user", text)
        self.engine._reasoning = VisibleReasoning(self.events.publish, task_id)
        self.engine._reasoning.plan(
            "Received request; using recent conversation, durable memory, and available tools.",
            steps=self.engine.max_steps,
        )

        try:
            answer, used = self.engine.run(
                task_id,
                text,
                task_type,
                manual_model_id,
                prompt_context,
                blocked_tools=self.personal.blocked_tools(user_id),
            )
            status = getattr(self.engine, "execution_status", "complete")
            persisted = self.tasks.finish(task_id, answer, status, execution_token=execution_token)
        except Exception as exc:
            crash_id = self.crashes.capture(exc, {"task_id": task_id})
            self.metrics.increment("task_failures_total", error=type(exc).__name__)
            answer = f"AIBA task failed [{crash_id}]: {type(exc).__name__}: {exc}"
            used = []
            from runtime.control import ExecutionStopped
            status = "cancelled" if isinstance(exc, ExecutionStopped) else "failed"
            persisted = self.tasks.finish(task_id, answer, status, execution_token=execution_token)

        if not persisted:
            status='cancelled';answer='A newer task attempt owns this task; inspect current task status.'
            self.engine.execution_status=status

        self.conversations.append(user_key, cid, "assistant", answer)

        if sid is not None:
            try:
                self.sessions.append(sid, summary=(answer[:400] or ""))
                self.sessions.close_session(sid)
            except Exception:
                pass

        learned_ids = []
        try:
            memory_paused = bool(user_id and "remember" in self.personal.blocked_tools(user_id))
            if not memory_paused and status == "complete":
                learned_ids = self.learner.learn(
                    text,
                    owner=self._memory_writer_owner(user_id),
                    as_user=self._memory_scope(user_id),
                    source=f"conversation:{cid}",
                )
        except Exception:
            learned_ids = []

        ref = self.dream.reflect(task_id, text, answer, used, owner=user_key, status=status)
        try:
            review = self.conversation_reviewer.review(task_id, cid, text, answer, used, status)
        except Exception:
            review = {"needs_review": False, "signals": []}
        proposal = self.improver.propose(task_id, text, used, answer) if propose_skill and used and status == "complete" else None
        self.metrics.increment("tasks_total", status=status)
        self.events.publish(
            "task_finished" if persisted else "task_attempt_stale",
            task_id=task_id,
            status=status,
            tools=used,
            reflection=str(ref),
            learned_memories=learned_ids,
            conversation_id=cid,
            skill_proposal=str(proposal) if proposal else None,
            self_improvement_review=review,
        )
        self._outcome.set({'status': status, 'result': answer, 'task_id': task_id,
                           'tools': used, 'conversation_id': cid})
        return answer

    def run(self):
        print("AIBA is ready. Tell me what you’d like to work on. Type /exit to quit.")
        print("Tip: /new starts a fresh conversation. Your durable memories remain available.")
        while True:
            try:
                text = input("You> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if text in {"/exit", "/quit"}:
                break
            if text == "/new":
                self._cli_conversation_id = f"cli-{uuid.uuid4()}"
                self.conversations.ensure("default", self._cli_conversation_id)
                print("AIBA> New conversation started.")
                continue
            if text:
                print("AIBA>", self.handle(text, conversation_id=self._cli_conversation_id))
        self.close()
