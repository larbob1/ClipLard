import json
import unittest
from unittest.mock import Mock,patch

from cliplard.local_llm import (ScoringCandidate,FixtureScorer,OllamaConfig,OllamaScorer,
    LocalInferenceError,parse_scores,MAX_RESPONSE_BYTES)


class LocalLLMTests(unittest.TestCase):
    def setUp(self):
        self.candidates=(ScoringCandidate("a","Example excerpt."),ScoringCandidate("b","Another excerpt."))
        self.payload=json.dumps({"scores":[{"id":"b","score":70,"reason":"Clear."},
                                           {"id":"a","score":80,"reason":"Standalone."}]}).encode()
        self.config=OllamaConfig("local-model:latest",confirmed_local=True)

    def response(self,connection,payload=None,status=200,headers=None):
        data=payload if payload is not None else json.dumps({"model":self.config.model,
                  "done":True,"response":self.payload.decode()}).encode()
        response=Mock()
        response.status=status
        response.getheader.side_effect=lambda name,default=None:(headers or {}).get(name,default)
        response.read.return_value=data
        connection.getresponse.return_value=response
        return response

    def test_fixture_validated_order_and_provenance(self):
        result=FixtureScorer(self.payload).score(self.candidates)
        self.assertTrue(result.simulated)
        self.assertEqual([(s.id,s.score) for s in result.scores],[("a",80),("b",70)])

    def test_scores_reject_unknown_duplicate_missing_and_extra_fields(self):
        for items in (
            [{"id":"a","score":80,"reason":"x"}],
            [{"id":"a","score":80,"reason":"x"},{"id":"a","score":80,"reason":"x"}],
            [{"id":"a","score":80,"reason":"x"},{"id":"c","score":80,"reason":"x"}],
            [{"id":"a","score":True,"reason":"x"},{"id":"b","score":80,"reason":"x"}],
            [{"id":"a","score":101,"reason":"x"},{"id":"b","score":80,"reason":"x"}],
            [{"id":"a","score":80,"reason":"x","action":"publish"},{"id":"b","score":80,"reason":"x"}],
        ):
            with self.subTest(items=items),self.assertRaises(LocalInferenceError):
                parse_scores(json.dumps({"scores":items}).encode(),self.candidates,simulated=True)

    def test_malformed_and_duplicate_json_rejected(self):
        for payload in (b'{"scores":[],"scores":[]}',b'{"scores":NaN}',b'\xff',b'{' ,b'x'*32769):
            with self.assertRaises(LocalInferenceError):
                FixtureScorer(payload).score(self.candidates)

    def test_config_requires_literal_loopback_and_explicit_trust(self):
        for kwargs in ({"host":"localhost"},{"host":"192.168.1.1"},{"host":"http://127.0.0.1"},
                       {"host":"127.0.0.2"},{"port":True},{"timeout_seconds":121},
                       {"confirmed_local":False},{"model":"foo:cloud"},{"model":"foo"},{"model":"https://x:tag"}):
            opts={"model":"local:latest","confirmed_local":True,**kwargs}
            with self.assertRaises(ValueError):
                OllamaConfig(**opts)
        self.assertEqual(OllamaConfig("local:latest",host="::1",confirmed_local=True).host,"::1")

    def test_fixed_request_and_valid_response(self):
        with patch("cliplard.local_llm.http.client.HTTPConnection") as factory:
            connection=factory.return_value
            response=self.response(connection)
            result=OllamaScorer(self.config).score(self.candidates)
            self.assertFalse(result.simulated)
            factory.assert_called_once_with("127.0.0.1",11434,timeout=60)
            self.assertEqual(connection.request.call_args.args,("POST","/api/generate"))
            body=json.loads(connection.request.call_args.kwargs["body"])
            self.assertFalse(body["stream"])
            self.assertEqual(body["model"],self.config.model)
            self.assertNotIn("tools",body)
            self.assertEqual(body["format"]["properties"]["scores"]["maxItems"],2)
            response.read.assert_called_once_with(MAX_RESPONSE_BYTES+1)
            connection.close.assert_called_once()

    def test_http_redirect_never_followed(self):
        with patch("cliplard.local_llm.http.client.HTTPConnection") as factory:
            connection=factory.return_value
            self.response(connection,status=302,headers={"Location":"https://example.invalid"})
            with self.assertRaisesRegex(LocalInferenceError,"http_error"):
                OllamaScorer(self.config).score(self.candidates)
            self.assertEqual(factory.call_count,1)
            self.assertEqual(connection.request.call_count,1)
            connection.close.assert_called_once()

    def test_response_bounds_and_envelope_validation(self):
        cases=((b'x'*(MAX_RESPONSE_BYTES+1),{}, "response_too_large"),
               (b'{}',{"Content-Length":str(MAX_RESPONSE_BYTES+1)},"response_too_large"),
               (b'{}',{"Content-Encoding":"gzip"},"invalid_response"),
               (b'{}',{"Content-Length":"3"},"invalid_response"),
               (b'{"done":false}',{},"invalid_response"),
               (b'{"model":"other:latest","done":true,"response":"{}"}',{},"invalid_response"))
        for payload,headers,code in cases:
            with self.subTest(code=code),patch("cliplard.local_llm.http.client.HTTPConnection") as factory:
                connection=factory.return_value
                self.response(connection,payload=payload,headers=headers)
                with self.assertRaisesRegex(LocalInferenceError,code):
                    OllamaScorer(self.config).score(self.candidates)
                connection.close.assert_called_once()

    def test_timeout_and_connection_errors_sanitized(self):
        for exc,code in ((TimeoutError("private"),"timeout"),(OSError("private"),"connection_failed")):
            with patch("cliplard.local_llm.http.client.HTTPConnection") as factory:
                connection=factory.return_value
                connection.request.side_effect=exc
                with self.assertRaisesRegex(LocalInferenceError,code) as caught:
                    OllamaScorer(self.config).score(self.candidates)
                self.assertNotIn("private",str(caught.exception))
                connection.close.assert_called_once()

    def test_request_bound_and_duplicate_candidates_no_connection(self):
        with patch("cliplard.local_llm.http.client.HTTPConnection") as factory:
            for candidates in ((self.candidates[0],self.candidates[0]),
                tuple(ScoringCandidate(str(i),"界"*4000) for i in range(20))):
                with self.assertRaises(ValueError):
                    OllamaScorer(self.config).score(candidates)
            factory.assert_not_called()
