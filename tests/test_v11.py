import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from models.credentials import CredentialCipher,CredentialError
from models.management import ProviderStore,PROVIDER_PRESETS
from models.intelligent_router import IntelligentRouter,classify_task

class FakeAdapter:
    def __init__(self,result=None,error=None,tokens=None):self.result=result or {'type':'final','response':'ok'};self.error=error;self.last_usage=tokens or {'prompt_tokens':100,'completion_tokens':50}
    def complete(self,messages,tools):
        if self.error:raise RuntimeError(self.error)
        return self.result

class V11Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=ProviderStore(Path(self.tmp.name)/'providers.db',CredentialCipher('test-master-key'))
    def tearDown(self):self.tmp.cleanup()
    def test_all_major_provider_presets_exist(self):
        expected={'openai','anthropic','google','xai','openrouter','groq','mistral','deepseek','together','perplexity','azure_openai','aws_bedrock','ollama','lmstudio','custom'}
        self.assertTrue(expected.issubset(PROVIDER_PRESETS))
    def test_credentials_encrypt_and_never_list_plaintext(self):
        i=self.store.add_provider('Primary','openai',api_key='super-secret')
        listed=self.store.get_provider(i)
        self.assertTrue(listed['has_api_key']);self.assertNotIn('api_key',listed)
        self.assertEqual(self.store.get_key(i),'super-secret')
        self.assertNotIn(b'super-secret',(Path(self.tmp.name)/'providers.db').read_bytes())
    def test_missing_master_key_rejects_stored_secret(self):
        store=ProviderStore(Path(self.tmp.name)/'other.db',CredentialCipher(''))
        with self.assertRaises(CredentialError):store.add_provider('X','openai',api_key='secret')
    def test_models_rules_and_cost_routing(self):
        p=self.store.add_provider('OpenAI','openai');expensive=self.store.add_model(p,'quality','Quality',['text','tools'],price_input=10,price_output=20);cheap=self.store.add_model(p,'cheap','Cheap',['text','tools'],price_input=.1,price_output=.2)
        self.store.set_rule('default','cost',['text','tools'])
        self.assertEqual(IntelligentRouter(self.store).candidates()[0]['id'],cheap)
    def test_failover_health_and_usage(self):
        p1=self.store.add_provider('One','openai',priority=1);p2=self.store.add_provider('Two','openai',priority=2)
        self.store.add_model(p1,'bad',capabilities=['text','tools']);self.store.add_model(p2,'good',capabilities=['text','tools'])
        router=IntelligentRouter(self.store);calls=[]
        def factory(provider,model,key):calls.append(model['model_id']);return FakeAdapter(error='down') if model['model_id']=='bad' else FakeAdapter()
        with patch('models.intelligent_router.build_managed_provider',side_effect=factory):result=router.complete([{'role':'user','content':'hello'}],[])
        self.assertEqual(result['response'],'ok');self.assertEqual(calls,['bad','good']);self.assertEqual(self.store.usage_summary()['totals']['requests'],2)
    def test_manual_and_legacy_routing_obey_rate_and_capability_constraints(self):
        from unittest.mock import Mock
        from models.provider import ProviderError
        pid=self.store.add_provider('Provider','custom')
        for name,capabilities,prices in [
            ('unknown',['tools'],(0,0)),('expensive',['tools'],(1,9)),('ineligible',['text'],(1,1))]:
            self.store.add_model(pid,name,capabilities=capabilities,price_input=prices[0],price_output=prices[1])
        self.store.set_rule('default',required_capabilities=['tools'],max_cost_per_million=5)
        legacy=Mock()
        router=IntelligentRouter(self.store,legacy)
        for choice in (None,'unknown','expensive','ineligible','missing'):
            with self.assertRaises(ProviderError):
                router.complete([],[],manual_model_id=choice)
        legacy.complete.assert_not_called()
        self.store.add_model(pid,'free',capabilities=['tools'],metadata={'pricing_confirmed':True})
        self.assertEqual(router.candidates()[0]['model_id'],'free')

    def test_reported_usage_preserves_partial_coverage_and_unknown_pricing(self):
        pid=self.store.add_provider('Local','lmstudio')
        self.store.add_model(pid,'model',capabilities=['text','tools'])
        adapter=FakeAdapter(tokens={'prompt_tokens':16,'completion_tokens':3,
                                    'prompt_tokens_details':{'cached_tokens':1}})
        with patch('models.intelligent_router.build_managed_provider',return_value=adapter):
            IntelligentRouter(self.store).complete([],[])
        totals=ProviderStore(self.store.path).usage_summary()['totals']
        self.assertEqual((totals['input_tokens'],totals['output_tokens'],totals['cached_tokens']),(16,3,1))
        self.assertIsNone(totals['reasoning_tokens'])
        self.assertIsNone(totals['known_estimated_cost'])
        self.assertEqual(totals['cost_unknown_requests'],1)

    def test_specialist_and_task_weighted_token_cost(self):
        provider=self.store.add_provider('Local','custom')
        general=self.store.add_model(provider,'generic',capabilities=['text','tools'],price_input=5,price_output=1)
        specialist=self.store.add_model(provider,'expert',capabilities=['text','tools'],
            price_input=1,price_output=12,metadata={'expertise':['research']})
        router=IntelligentRouter(self.store)
        self.assertEqual(router.candidates('research')[0]['id'],specialist)
        self.store.set_rule('research','cost',['text','tools'])
        self.assertEqual(router.candidates('research')[0]['id'],general)
        for n in range(3):
            self.store.record_usage(request_id=str(n),task_type='research',provider_id=provider,model_id='generic',
                status='success',input_tokens=1000,output_tokens=10,estimated_cost=.01,latency_ms=1,error=None)
        self.assertEqual(router.candidates('research')[0]['id'],specialist)

    def test_repeated_large_observation_preserves_original_and_new_evidence(self):
        from unittest.mock import Mock
        from reasoning.engine import ReasoningEngine
        from tools.base import ToolResult
        provider,registry,retrieval,tasks=Mock(),Mock(),Mock(),Mock()
        action={'type':'tool_call','tool':'read_file','arguments':{'path':'test.txt'}}
        provider.complete.side_effect=[action,action,action,{'type':'final','response':'ok'}]
        first,changed='x'*1500,'y'*1500
        registry.execute.side_effect=[ToolResult(True,value) for value in (first,first,changed)]
        tasks.get.return_value=None
        tasks.actions.return_value=tasks.plan.return_value=registry.schemas.return_value=retrieval.retrieve.return_value=[]
        engine=ReasoningEngine(provider,registry,retrieval,tasks)
        result,used=engine.run('fixture','read the evidence')
        self.assertEqual((result,len(used)),('ok',3))
        content=[m['content'] for m in provider.complete.call_args.args[0] if m['content'].startswith('Tool result:')]
        self.assertEqual(len(content),3)
        self.assertIn(first,content[0]);self.assertLess(len(content[1]),300);self.assertIn(changed,content[2])

    def test_classifier(self):
        self.assertEqual(classify_task([{'role':'user','content':'Debug this Python API'}]),'coding')

if __name__=='__main__':unittest.main()
