"""Setup API tests using real profile stores and labeled provider-boundary fixtures."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from agent.enhanced_loop import AgentLoop
from api.server import create_app
from tests.test_phase9_loop import make_settings


class GuidedSetupTests(unittest.TestCase):
    def test_free_local_and_existing_provider_verification(self):
        for kind in ('openrouter','groq','ollama','lmstudio'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                settings=make_settings(Path(tmp))
                loop=AgentLoop(settings=settings,interactive=False,start_worker=False)
                try:
                    client=TestClient(create_app(loop))
                    headers={'Authorization':'Bearer '+settings.api_token}
                    payload={'kind':kind,'model':'fixture-model','free':kind in {'openrouter','groq'}}
                    models=[{'id':'fixture-model','allowance':'fixture limit'}]
                    with patch('onboarding.guided.free_models',return_value=models), \
                         patch('onboarding.guided.groq_free_models',return_value=models), \
                         patch('onboarding.guided.free_terms',return_value={}), \
                         patch('models.provider.discover_managed_models',return_value=models), \
                         patch('models.provider.build_managed_provider') as build:
                        self.assertEqual(client.post('/v1/setup/discover',json=payload,headers=headers).json()['models'],models)
                        self.assertEqual(client.post('/v1/setup/verify',json=payload).status_code,401)
                        build.return_value.complete.return_value={'type':'final','response':'OK'}
                        self.assertEqual(client.post('/v1/setup/verify',json=payload,headers=headers).status_code,422)
                        self.assertFalse(loop.providers.list_models())
                        build.return_value.complete.return_value={'type':'tool_call','tool':'confirm_setup','arguments':{}}
                        self.assertTrue(client.post('/v1/setup/verify',json=payload,headers=headers).json()['verified'])
                        self.assertTrue(client.post('/v1/setup/complete',headers=headers).json()['complete'])
                        self.assertEqual(loop.providers.list_models()[0]['model_id'],'fixture-model')
                finally:
                    loop.close()
