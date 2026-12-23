# Spike 40, Claude half (GitHub Actions run 50568807767, 2026-12-20)
```

== ai-sdk-python / claude
schema-valid first try: 20/20 (100%)
provenance pass:        556/560 (99%) values (valid runs)
  spans: 116/120 (97%); printed string at least in the pointed paragraph: 120/120 (100%)
field correctness:      520/520 (100%) over valid runs; 520/520 (100%) over all runs
valid runs with other than 2 index-test entries: 0
model ids reported:     ['None']

== instructor-litellm / claude
schema-valid first try: 0/20 (0%)
provenance pass:        n/a values (valid runs)
  spans: n/a; printed string at least in the pointed paragraph: n/a
field correctness:      n/a over valid runs; 0/520 (0%) over all runs
valid runs with other than 2 index-test entries: 0
model ids reported:     ['None']
  error x20: InstructorRetryException: litellm.BadRequestError: AnthropicException - {"type":"error","error":{"type":"invalid_request_error","message":"Schemas contains too 

== pydantic-ai / claude
schema-valid first try: 20/20 (100%)
provenance pass:        548/560 (98%) values (valid runs)
  spans: 108/120 (90%); printed string at least in the pointed paragraph: 120/120 (100%)
field correctness:      520/520 (100%) over valid runs; 520/520 (100%) over all runs
valid runs with other than 2 index-test entries: 0
model ids reported:     ['claude-opus-5-5']
```
