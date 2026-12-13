import unittest
from computer.remote_transport import RemoteNodeTransport, RemoteNodeRequestVerifier, sign_request, verify_request

class RemoteNodeTransportTests(unittest.TestCase):
    def test_signature_binds_method_path_body_nonce_and_time(self):
        token="x"*40; body=b'{"action":"screen"}'; ts=1000; nonce="n1"
        sig=sign_request(token,"POST","/v1/action",body,ts,nonce)
        self.assertTrue(verify_request(token,"POST","/v1/action",body,ts,nonce,sig,now=1000))
        self.assertFalse(verify_request(token,"POST","/v1/action",b"{}",ts,nonce,sig,now=1000))
        self.assertFalse(verify_request(token,"POST","/v1/action",body,ts,"n2",sig,now=1000))
        self.assertFalse(verify_request(token,"POST","/v1/action",body,ts,nonce,sig,now=1200))

    def test_server_verifier_rejects_nonce_replay(self):
        token="x"*40;body=b'{}';ts=1000;nonce="once";sig=sign_request(token,"POST","/v1/action",body,ts,nonce);v=RemoteNodeRequestVerifier(token)
        self.assertTrue(v.verify("POST","/v1/action",body,str(ts),nonce,sig,now=1000))
        self.assertFalse(v.verify("POST","/v1/action",body,str(ts),nonce,sig,now=1000))

    def test_transport_requires_https_and_strong_token(self):
        with self.assertRaises(ValueError):RemoteNodeTransport("http://node.test","x"*40)
        with self.assertRaises(ValueError):RemoteNodeTransport("https://node.test","short")


class RemoteNodeBoundaryTests(unittest.TestCase):
    def test_full_cache_retains_live_nonce_and_future_signature(self):
        token='x'*40;v=RemoteNodeRequestVerifier(token,max_nonces=1)
        def check(nonce,ts,now):
            return v.verify('POST','/v1/action',b'{}',str(ts),nonce,
                sign_request(token,'POST','/v1/action',b'{}',ts,nonce),now=now)
        self.assertTrue(check('future',1060,1000))
        self.assertFalse(check('other',1001,1001))
        self.assertFalse(check('future',1060,1061))
        self.assertTrue(check('new',1121,1121))

    def test_origin_and_pin_validation(self):
        for origin in ('https://user:password@node.test','https://node.test/path',
                       'https://node.test?redirect=1','https://node.test/#secret'):
            with self.subTest(origin=origin),self.assertRaises(ValueError):
                RemoteNodeTransport(origin,'x'*40)
        with self.assertRaises(ValueError):
            RemoteNodeTransport('https://node.test','x'*40,cert_sha256='bad')

    def test_pin_checked_before_sending_action(self):
        from unittest.mock import patch,MagicMock
        connection=MagicMock();connection.sock.getpeercert.return_value=b'wrong certificate'
        with patch('computer.remote_transport.http.client.HTTPSConnection',return_value=connection):
            with self.assertRaises(PermissionError):
                RemoteNodeTransport('https://node.test','x'*40,cert_sha256='0'*64,node_id='fixture-node').call('click',{'x':1})
        connection.connect.assert_called_once()
        connection.request.assert_not_called()
        connection.close.assert_called_once()

    def test_no_redirect_or_oversized_response_is_accepted(self):
        from unittest.mock import patch,MagicMock
        for status,body in ((302,b'{}'),(200,b'x'*(1024*1024+1))):
            connection=MagicMock();response=connection.getresponse.return_value
            response.status=status;response.getheader.return_value='identity';response.read.return_value=body
            with self.subTest(status=status),patch('computer.remote_transport.http.client.HTTPSConnection',return_value=connection):
                with self.assertRaises(PermissionError):
                    RemoteNodeTransport('https://node.test','x'*40,node_id='fixture-node').call('click',{})
            self.assertEqual(connection.request.call_count,1)
            connection.close.assert_called_once()

if __name__=="__main__":unittest.main()
