# Groq live results

Written by `scripts/groq_probe.py`; do not edit by hand. Redacted: statuses, error types, shortened error messages, header names and body shapes (keys and types; `= x` is a literal protocol value). No model output, IDs or keys. Each row was **observed once**, on one account and tier: it shows what Groq did then, not a guarantee.

- Run: 2026-12-25 07:23 UTC, 49 requests
- Default model: `openai/gpt-oss-20b`
- Stopped early: no

| Probe | Rows | Question | Model | Status | Result |
| --- | --- | --- | --- | --- | --- |
| `models_list` | A6, M6 | GET /models: field shape | `-` | 200 | accepted; 11 models listed for this key; catalogue models not listed: llama-3.1-8b-instant, llama-3.3-70b-versatile, meta-models/muse-spark-open, minimaxai/minimax-m2.7 |
| `chat_baseline` | C13, E6, E10 | Plain Chat request: body, x_groq.id, headers | `openai/gpt-oss-20b` | 200 | accepted |
| `chat_stream` | ST1, ST2, ST4 | Chat stream: chunk fields, comments, [DONE] | `openai/gpt-oss-20b` | 200 | stream: 0 event names, 1 [DONE], 0 comment lines, 0 error chunks |
| `responses_baseline` | R5, R10, R11, E10 | Plain /responses request | `openai/gpt-oss-20b` | 200 | accepted |
| `responses_stream` | R15, ST4 | /responses stream: event names | `openai/gpt-oss-20b` | 200 | stream: 11 event names, 0 [DONE], 0 comment lines, 0 error chunks |
| `explain_schema` | S2, §3 | FlightCheck's own strict schema is accepted | `openai/gpt-oss-20b` | 200 | accepted |
| `logprobs_true` | C2, E1 | logprobs: true | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "`logprobs` is not supported with this model" |
| `logprobs_false` | C2 | logprobs: false | `openai/gpt-oss-20b` | 200 | accepted |
| `name_user` | C2, C3 | name on a user message | `openai/gpt-oss-20b` | 200 | accepted |
| `name_assistant` | C2, C3 | name on an assistant message | `openai/gpt-oss-20b` | 200 | accepted |
| `name_tool` | C2, C3 | name on a tool message | `openai/gpt-oss-20b` | 200 | accepted |
| `frequency_penalty` | C5 | frequency_penalty: 0.5 | `openai/gpt-oss-20b` | 200 | accepted |
| `presence_penalty` | C5 | presence_penalty: 0.5 | `openai/gpt-oss-20b` | 200 | accepted |
| `chat_metadata` | C5 | metadata on Chat | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "`metadata` is not supported with this model" |
| `chat_store` | C5 | store: true on Chat | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "`store` is not supported with this model" |
| `schema_stream` | S5 | json_schema with stream | `openai/gpt-oss-20b` | 200 | stream: 0 event names, 1 [DONE], 0 comment lines, 0 error chunks |
| `schema_tools` | S5, T9 | json_schema with tools | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "json mode cannot be combined with tool/function calling" |
| `reasoning_both` | M5 | reasoning_format with include_reasoning | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "cannot specify both `include_reasoning` and `reasoning_format`" |
| `responses_store_true` | R4, R5 | store: true | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "Field 'store' only supports false or null" |
| `responses_store_false` | R5 | store: false | `openai/gpt-oss-20b` | 200 | accepted |
| `previous_response_id` | R3, R4, R6 | previous_response_id | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "Field 'previous_response_id' is not supported" |
| `include` | R4 | include | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "Field 'include' is not supported" |
| `safety_identifier` | R4 | safety_identifier | `openai/gpt-oss-20b` | 200 | accepted |
| `prompt_cache_key` | R4 | prompt_cache_key | `openai/gpt-oss-20b` | 200 | accepted |
| `prompt` | R4 | prompt (reusable prompt) | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "Field 'prompt' is not supported" |
| `truncation` | R7 | truncation: auto | `openai/gpt-oss-20b` | 200 | accepted |
| `background` | R8 | background: true | `openai/gpt-oss-20b` | 429 | error requests / rate_limit_exceeded; "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"; rate limited; repeated once |
| `background` | R8 | background: true | `openai/gpt-oss-20b` | 200 | accepted |
| `input_file` | R13 | input_file part | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "Input contains unsupported content types or unsupported content fields" |
| `input_audio` | R13 | input_audio part | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "invalid JSON body" |
| `tool_call` | T10, T4 | /responses function call | `openai/gpt-oss-20b` | 200 | accepted |
| `tool_continuation` | T10 | function_call_output replayed by call_id | `openai/gpt-oss-20b` | 429 | error requests / rate_limit_exceeded; "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"; rate limited; repeated once |
| `tool_continuation` | T10 | function_call_output replayed by call_id | `openai/gpt-oss-20b` | 200 | accepted |
| `tool_bad_enum` | T6, E1 | Tool arguments that break the schema (attempt) | `openai/gpt-oss-20b` | 429 | error requests / rate_limit_exceeded; "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"; rate limited; repeated once |
| `tool_bad_enum` | T6, E1 | Tool arguments that break the schema (attempt) | `openai/gpt-oss-20b` | 400 | error invalid_request_error / tool_use_failed; "Tool choice is required, but model did not call a tool" |
| `tool_unknown` | T6, E1 | A call to a tool that was not given (attempt) | `openai/gpt-oss-20b` | 429 | error requests / rate_limit_exceeded; "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"; rate limited; repeated once |
| `tool_unknown` | T6, E1 | A call to a tool that was not given (attempt) | `openai/gpt-oss-20b` | 400 | error invalid_request_error / tool_use_failed; "Tool choice is required, but model did not call a tool" |
| `stream_bad_enum` | ST3 | Mid-stream error through a bad tool call (attempt) | `openai/gpt-oss-20b` | 429 | error requests / rate_limit_exceeded; "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"; rate limited; repeated once |
| `stream_bad_enum` | ST3 | Mid-stream error through a bad tool call (attempt) | `openai/gpt-oss-20b` | 200 | stream: 1 event names, 0 [DONE], 0 comment lines, 1 error chunks |
| `stream_cut_json` | ST3 | Mid-stream error through cut-off JSON mode (attempt) | `openai/gpt-oss-20b` | 429 | error requests / rate_limit_exceeded; "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing"; rate limited; repeated once |
| `stream_cut_json` | ST3 | Mid-stream error through cut-off JSON mode (attempt) | `openai/gpt-oss-20b` | 200 | stream: 1 event names, 0 [DONE], 0 comment lines, 1 error chunks |
| `budget_over_maximum` | §2, §1.8 | max_completion_tokens above the maximum | `openai/gpt-oss-20b` | 400 | error invalid_request_error; "`max_completion_tokens` must be less than or equal to `65536`, the maximum value for `max_completion_tokens` is less than the `context_window` for this model" |
| `unknown_model` | E1, §2 | Unknown model | `openai/flightcheck-no-such-model` | 404 | error invalid_request_error / model_not_found; "The model `openai/flightcheck-no-such-model` does not exist or you do not have access to it." |
| `unknown_path` | E1 | Unknown path | `openai/gpt-oss-20b` | 404 | error invalid_request_error / unknown_url; "Unknown request URL: POST /openai/v1/flightcheck-no-such-path. Please check the URL for typos, or see the docs at https://console.groq.com/docs/" |
| `large_body` | E8, E1 | Body of about 32 MiB | `openai/gpt-oss-20b` | 413 | error invalid_request_error / request_too_large; "Request Entity Too Large" |
| `schema_strict_safeguard` | S3, S7 | strict: true on a best-effort model | `openai/gpt-oss-safeguard-20b` | 200 | accepted |
| `browser_search_qwen` | R9 | browser_search on a non-GPT-OSS model | `qwen/qwen3.8-27b` | 400 | error invalid_request_error; "code=400, message=tools[0].type must be one of [function, mcp], type=invalid_request_error" |
| `schema_llama` | S7, M2 | json_schema on a model outside S3 (Enterprise only) | `llama-3.1-8b-instant` | 404 | error invalid_request_error / model_not_found; "The model `llama-3.1-8b-instant` does not exist or you do not have access to it." |
| `invalid_key` | A3, E1 | A made-up key (401 expected) | `-` | 401 | error invalid_request_error / invalid_api_key; "Invalid API Key" |

## Header names seen

`alt-svc`, `cache-control`, `cf-cache-status`, `cf-ray`, `connection`, `content-encoding`, `content-length`, `content-type`, `date`, `nel`, `report-to`, `retry-after`, `server`, `set-cookie`, `strict-transport-security`, `transfer-encoding`, `vary`, `via`, `x-groq-region`, `x-ratelimit-limit-requests`, `x-ratelimit-limit-tokens`, `x-ratelimit-remaining-requests`, `x-ratelimit-remaining-tokens`, `x-ratelimit-reset-requests`, `x-ratelimit-reset-tokens`, `x-request-id`

## Rate-limit sizes seen (E7)

- `openai/gpt-oss-20b`: `x-ratelimit-limit-requests` = 100
- `openai/gpt-oss-20b`: `x-ratelimit-limit-tokens` = 8000
- `openai/gpt-oss-safeguard-20b`: `x-ratelimit-limit-requests` = 100
- `openai/gpt-oss-safeguard-20b`: `x-ratelimit-limit-tokens` = 2000

## Shapes

### `models_list` — HTTP 200

```json
{
 "object": "= list",
 "data": [
  {
   "model_card": "string",
   "id": "string",
   "object": "= model",
   "created": "integer",
   "owned_by": "string",
   "active": true,
   "context_window": "integer",
   "public_apps": null,
   "max_completion_tokens": "integer",
   "hugging_face_id": "string",
   "name": "string",
   "input_modalities": [
    "string"
   ],
   "output_modalities": [
    "string"
   ],
   "context_length": "integer",
   "max_output_length": "integer"
  },
  {
   "id": "string",
   "object": "= model",
   "created": "integer",
   "owned_by": "string",
   "active": true,
   "context_window": "integer",
   "public_apps": null,
   "max_completion_tokens": "integer",
   "name": "string",
   "input_modalities": [
    "string"
   ],
   "output_modalities": [
    "string"
   ],
   "context_length": "integer",
   "max_output_length": "integer",
   "pricing": {
    "prompt": "string",
    "completion": "string",
    "image": "string",
    "request": "string",
    "input_cache_read": "string"
   },
   "supported_sampling_parameters": [
    "string"
   ]
  },
  {
   "model_card": "string",
   "id": "string",
   "object": "= model",
   "created": "integer",
   "owned_by": "string",
   "active": true,
   "context_window": "integer",
   "public_apps": null,
   "max_completion_tokens": "integer",
   "hugging_face_id": "string",
   "name": "string",
   "input_modalities": [
    "string"
   ],
   "output_modalities": [
    "string"
   ],
   "context_length": "integer",
   "max_output_length": "integer",
   "pricing": {
    "prompt": "string",
    "completion": "string",
    "image": "string",
    "request": "string",
    "input_cache_read": "string"
   },
   "supported_sampling_parameters": [
    "string"
   ],
   "supported_features": [
    "string"
   ]
  },
  {
   "id": "string",
   "object": "= model",
   "created": "integer",
   "owned_by": "string",
   "active": true,
   "context_window": "integer",
   "public_apps": null,
   "max_completion_tokens": "integer",
   "name": "string",
   "input_modalities": [
    "string"
   ],
   "output_modalities": [
    "string"
   ],
   "context_length": "integer",
   "max_output_length": "integer",
   "pricing": {
    "prompt": "string",
    "completion": "string",
    "image": "string",
    "request": "string",
    "input_cache_read": "string"
   },
   "supported_sampling_parameters": [
    "string"
   ],
   "supported_features": [
    "string"
   ]
  },
  {
   "id": "string",
   "object": "= model",
   "created": "integer",
   "owned_by": "string",
   "active": true,
   "context_window": "integer",
   "public_apps": null,
   "max_completion_tokens": "integer",
   "hugging_face_id": "string",
   "name": "string",
   "input_modalities": [
    "string"
   ],
   "output_modalities": [
    "string"
   ],
   "context_length": "integer",
   "max_output_length": "integer",
   "supported_sampling_parameters": [
    "string"
   ],
   "supported_features": [
    "string"
   ]
  },
  {
   "id": "string",
   "object": "= model",
   "created": "integer",
   "owned_by": "string",
   "active": true,
   "context_window": "integer",
   "public_apps": null,
   "max_completion_tokens": "integer",
   "name": "string",
   "input_modalities": [
    "string"
   ],
   "output_modalities": [
    "string"
   ],
   "context_length": "integer",
   "max_output_length": "integer",
   "pricing": {
    "prompt": "string",
    "image": "string",
    "request": "string",
    "input_cache_read": "string"
   }
  }
 ]
}
```

### `chat_baseline` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `chat_stream` — HTTP 200

```json
{
 "events": {},
 "data_types": {},
 "done_lines": 1,
 "comment_lines": 0,
 "errors": [],
 "chunk_shapes": [
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "role": "= assistant",
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ],
   "x_groq": {
    "id": "string",
    "seed": "integer"
   }
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "reasoning": "string",
      "channel": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {},
     "logprobs": null,
     "finish_reason": "= stop"
    }
   ],
   "x_groq": {
    "id": "string",
    "usage": {
     "queue_time": "number",
     "prompt_tokens": "integer",
     "prompt_time": "number",
     "completion_tokens": "integer",
     "completion_time": "number",
     "total_tokens": "integer",
     "total_time": "number",
     "completion_tokens_details": {
      "reasoning_tokens": "integer"
     }
    }
   },
   "usage": {
    "queue_time": "number",
    "prompt_tokens": "integer",
    "prompt_time": "number",
    "completion_tokens": "integer",
    "completion_time": "number",
    "total_tokens": "integer",
    "total_time": "number",
    "completion_tokens_details": {
     "reasoning_tokens": "integer"
    }
   }
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [],
   "usage": {
    "queue_time": "number",
    "prompt_tokens": "integer",
    "prompt_time": "number",
    "completion_tokens": "integer",
    "completion_time": "number",
    "total_tokens": "integer",
    "total_time": "number",
    "completion_tokens_details": {
     "reasoning_tokens": "integer"
    }
   },
   "service_tier": "= on_demand"
  }
 ]
}
```

### `responses_baseline` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `responses_stream` — HTTP 200

```json
{
 "events": {
  "response.created": 1,
  "response.in_progress": 1,
  "response.output_item.added": 2,
  "response.content_part.added": 2,
  "response.reasoning_text.delta": 7,
  "response.output_text.delta": 1,
  "response.reasoning_text.done": 1,
  "response.content_part.done": 2,
  "response.output_item.done": 2,
  "response.output_text.done": 1,
  "response.completed": 1
 },
 "data_types": {
  "response.created": 1,
  "response.in_progress": 1,
  "response.output_item.added": 2,
  "response.content_part.added": 2,
  "response.reasoning_text.delta": 7,
  "response.output_text.delta": 1,
  "response.reasoning_text.done": 1,
  "response.content_part.done": 2,
  "response.output_item.done": 2,
  "response.output_text.done": 1,
  "response.completed": 1
 },
 "done_lines": 0,
 "comment_lines": 0,
 "errors": [],
 "chunk_shapes": [
  {
   "type": "= response.created",
   "sequence_number": "integer",
   "response": {
    "id": "string",
    "object": "= response",
    "status": "= in_progress",
    "created_at": "integer",
    "output": [],
    "previous_response_id": null,
    "model": "string",
    "reasoning": {
     "effort": "string"
    },
    "max_output_tokens": "integer",
    "text": {
     "format": {
      "type": "= text"
     }
    },
    "tools": [],
    "tool_choice": "string",
    "truncation": "string",
    "metadata": {},
    "groq": null,
    "temperature": "integer",
    "top_p": "integer",
    "user": null,
    "service_tier": "= default",
    "background": false,
    "error": null,
    "incomplete_details": null,
    "parallel_tool_calls": true,
    "store": false,
    "top_logprobs": null,
    "max_tool_calls": null
   }
  },
  {
   "type": "= response.in_progress",
   "sequence_number": "integer",
   "response": {
    "id": "string",
    "object": "= response",
    "status": "= in_progress",
    "created_at": "integer",
    "output": [],
    "previous_response_id": null,
    "model": "string",
    "reasoning": {
     "effort": "string"
    },
    "max_output_tokens": "integer",
    "text": {
     "format": {
      "type": "= text"
     }
    },
    "tools": [],
    "tool_choice": "string",
    "truncation": "string",
    "metadata": {},
    "groq": null,
    "temperature": "integer",
    "top_p": "integer",
    "user": null,
    "service_tier": "= default",
    "background": false,
    "error": null,
    "incomplete_details": null,
    "parallel_tool_calls": true,
    "store": false,
    "top_logprobs": null,
    "max_tool_calls": null
   }
  },
  {
   "type": "= response.output_item.added",
   "sequence_number": "integer",
   "output_index": "integer",
   "item": {
    "type": "= reasoning",
    "id": "string",
    "summary": []
   }
  },
  {
   "type": "= response.content_part.added",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "part": {
    "type": "= reasoning_text",
    "text": "string",
    "annotations": [],
    "logprobs": null
   }
  },
  {
   "type": "= response.reasoning_text.delta",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "delta": "string"
  },
  {
   "type": "= response.output_item.added",
   "sequence_number": "integer",
   "output_index": "integer",
   "item": {
    "type": "= message",
    "id": "string",
    "role": "= assistant",
    "content": []
   }
  },
  {
   "type": "= response.content_part.added",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "part": {
    "type": "= output_text",
    "text": "string",
    "annotations": [],
    "logprobs": null
   }
  },
  {
   "type": "= response.output_text.delta",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "delta": "string",
   "logprobs": []
  },
  {
   "type": "= response.reasoning_text.done",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "text": "string"
  },
  {
   "type": "= response.content_part.done",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "part": {
    "type": "= reasoning_text",
    "text": "string",
    "annotations": [],
    "logprobs": null
   }
  },
  {
   "type": "= response.output_item.done",
   "sequence_number": "integer",
   "output_index": "integer",
   "item": {
    "type": "= reasoning",
    "id": "string",
    "content": [
     {
      "type": "= reasoning_text",
      "text": "string"
     }
    ],
    "summary": []
   }
  },
  {
   "type": "= response.output_text.done",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "text": "string",
   "logprobs": []
  },
  {
   "type": "= response.content_part.done",
   "sequence_number": "integer",
   "item_id": "string",
   "output_index": "integer",
   "content_index": "integer",
   "part": {
    "type": "= output_text",
    "text": "string",
    "annotations": [],
    "logprobs": null
   }
  },
  {
   "type": "= response.output_item.done",
   "sequence_number": "integer",
   "output_index": "integer",
   "item": {
    "type": "= message",
    "id": "string",
    "status": "= completed",
    "role": "= assistant",
    "content": [
     {
      "type": "= output_text",
      "text": "string",
      "annotations": [],
      "logprobs": []
     }
    ]
   }
  },
  {
   "type": "= response.completed",
   "sequence_number": "integer",
   "response": {
    "id": "string",
    "object": "= response",
    "status": "= completed",
    "created_at": "integer",
    "output": [
     {
      "type": "= reasoning",
      "id": "string",
      "content": [
       {
        "type": "= reasoning_text",
        "text": "string"
       }
      ],
      "summary": []
     },
     {
      "type": "= message",
      "id": "string",
      "status": "= completed",
      "role": "= assistant",
      "content": [
       {
        "type": "= output_text",
        "text": "string",
        "annotations": [],
        "logprobs": []
       }
      ]
     }
    ],
    "previous_response_id": null,
    "model": "string",
    "reasoning": {
     "effort": "string"
    },
    "max_output_tokens": "integer",
    "text": {
     "format": {
      "type": "= text"
     }
    },
    "tools": [],
    "tool_choice": "string",
    "truncation": "string",
    "metadata": {},
    "groq": null,
    "temperature": "integer",
    "top_p": "integer",
    "user": null,
    "service_tier": "= default",
    "background": false,
    "error": null,
    "incomplete_details": null,
    "usage": {
     "input_tokens": "integer",
     "input_tokens_details": {
      "cached_tokens": "integer"
     },
     "output_tokens": "integer",
     "output_tokens_details": {
      "reasoning_tokens": "integer"
     },
     "total_tokens": "integer"
    },
    "parallel_tool_calls": true,
    "store": false,
    "top_logprobs": null,
    "max_tool_calls": null
   }
  }
 ]
}
```

### `explain_schema` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `logprobs_true` — HTTP 400

```json
{
 "error": {
  "message": "`logprobs` is not supported with this model",
  "type": "= invalid_request_error",
  "param": "string"
 }
}
```

### `logprobs_false` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `name_user` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= length"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `name_assistant` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `name_tool` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `frequency_penalty` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `presence_penalty` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `chat_metadata` — HTTP 400

```json
{
 "error": {
  "message": "`metadata` is not supported with this model",
  "type": "= invalid_request_error",
  "param": "string"
 }
}
```

### `chat_store` — HTTP 400

```json
{
 "error": {
  "message": "`store` is not supported with this model",
  "type": "= invalid_request_error",
  "param": "string"
 }
}
```

### `schema_stream` — HTTP 200

```json
{
 "events": {},
 "data_types": {},
 "done_lines": 1,
 "comment_lines": 0,
 "errors": [],
 "chunk_shapes": [
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "role": "= assistant",
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ],
   "x_groq": {
    "id": "string",
    "seed": "integer"
   }
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "reasoning": "string",
      "channel": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {},
     "logprobs": null,
     "finish_reason": "= stop"
    }
   ],
   "x_groq": {
    "id": "string",
    "usage": {
     "queue_time": "number",
     "prompt_tokens": "integer",
     "prompt_time": "number",
     "completion_tokens": "integer",
     "completion_time": "number",
     "total_tokens": "integer",
     "total_time": "number",
     "completion_tokens_details": {
      "reasoning_tokens": "integer"
     }
    }
   },
   "usage": {
    "queue_time": "number",
    "prompt_tokens": "integer",
    "prompt_time": "number",
    "completion_tokens": "integer",
    "completion_time": "number",
    "total_tokens": "integer",
    "total_time": "number",
    "completion_tokens_details": {
     "reasoning_tokens": "integer"
    }
   }
  }
 ]
}
```

### `schema_tools` — HTTP 400

```json
{
 "error": {
  "message": "json mode cannot be combined with tool/function calling",
  "type": "= invalid_request_error",
  "param": "string"
 }
}
```

### `reasoning_both` — HTTP 400

```json
{
 "error": {
  "message": "cannot specify both `include_reasoning` and `reasoning_format`",
  "type": "= invalid_request_error"
 }
}
```

### `responses_store_true` — HTTP 400

```json
{
 "error": {
  "message": "Field 'store' only supports false or null",
  "type": "= invalid_request_error"
 }
}
```

### `responses_store_false` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `previous_response_id` — HTTP 400

```json
{
 "error": {
  "message": "Field 'previous_response_id' is not supported",
  "type": "= invalid_request_error"
 }
}
```

### `include` — HTTP 400

```json
{
 "error": {
  "message": "Field 'include' is not supported",
  "type": "= invalid_request_error"
 }
}
```

### `safety_identifier` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "safety_identifier": "string",
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `prompt_cache_key` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "prompt_cache_key": "string",
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `prompt` — HTTP 400

```json
{
 "error": {
  "message": "Field 'prompt' is not supported",
  "type": "= invalid_request_error"
 }
}
```

### `truncation` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `background` — HTTP 429

```json
{
 "error": {
  "message": "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing",
  "type": "= requests",
  "code": "= rate_limit_exceeded"
 }
}
```

### `background` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `input_file` — HTTP 400

```json
{
 "error": {
  "message": "Input contains unsupported content types or unsupported content fields",
  "type": "= invalid_request_error"
 }
}
```

### `input_audio` — HTTP 400

```json
{
 "error": {
  "message": "invalid JSON body",
  "type": "= invalid_request_error"
 }
}
```

### `tool_call` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= function_call",
   "id": "string",
   "status": "= completed",
   "call_id": "string",
   "name": "string",
   "arguments": "string"
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [
  {
   "type": "= function",
   "name": "string",
   "description": "string",
   "parameters": {
    "additionalProperties": false,
    "properties": {
     "city": {
      "type": "= string"
     },
     "unit": {
      "enum": [
       "string"
      ],
      "type": "= string"
     }
    },
    "required": [
     "string"
    ],
    "type": "= object"
   },
   "strict": null
  }
 ],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `tool_continuation` — HTTP 429

```json
{
 "error": {
  "message": "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing",
  "type": "= requests",
  "code": "= rate_limit_exceeded"
 }
}
```

### `tool_continuation` — HTTP 200

```json
{
 "id": "string",
 "object": "= response",
 "status": "= completed",
 "created_at": "integer",
 "output": [
  {
   "type": "= reasoning",
   "id": "string",
   "status": "= completed",
   "content": [
    {
     "type": "= reasoning_text",
     "text": "string"
    }
   ],
   "summary": []
  },
  {
   "type": "= message",
   "id": "string",
   "status": "= completed",
   "role": "= assistant",
   "content": [
    {
     "type": "= output_text",
     "text": "string",
     "annotations": [],
     "logprobs": null
    }
   ]
  }
 ],
 "previous_response_id": null,
 "model": "string",
 "reasoning": {
  "effort": "string"
 },
 "max_output_tokens": "integer",
 "text": {
  "format": {
   "type": "= text"
  }
 },
 "tools": [
  {
   "type": "= function",
   "name": "string",
   "description": "string",
   "parameters": {
    "additionalProperties": false,
    "properties": {
     "city": {
      "type": "= string"
     },
     "unit": {
      "enum": [
       "string"
      ],
      "type": "= string"
     }
    },
    "required": [
     "string"
    ],
    "type": "= object"
   },
   "strict": null
  }
 ],
 "tool_choice": "string",
 "truncation": "string",
 "metadata": {},
 "groq": null,
 "temperature": "integer",
 "top_p": "integer",
 "user": null,
 "service_tier": "= default",
 "background": false,
 "error": null,
 "incomplete_details": null,
 "usage": {
  "input_tokens": "integer",
  "input_tokens_details": {
   "cached_tokens": "integer"
  },
  "output_tokens": "integer",
  "output_tokens_details": {
   "reasoning_tokens": "integer"
  },
  "total_tokens": "integer"
 },
 "parallel_tool_calls": true,
 "store": false,
 "top_logprobs": null,
 "max_tool_calls": null
}
```

### `tool_bad_enum` — HTTP 429

```json
{
 "error": {
  "message": "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing",
  "type": "= requests",
  "code": "= rate_limit_exceeded"
 }
}
```

### `tool_bad_enum` — HTTP 400

```json
{
 "error": {
  "message": "Tool choice is required, but model did not call a tool",
  "type": "= invalid_request_error",
  "code": "= tool_use_failed",
  "failed_generation": "string"
 }
}
```

### `tool_unknown` — HTTP 429

```json
{
 "error": {
  "message": "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing",
  "type": "= requests",
  "code": "= rate_limit_exceeded"
 }
}
```

### `tool_unknown` — HTTP 400

```json
{
 "error": {
  "message": "Tool choice is required, but model did not call a tool",
  "type": "= invalid_request_error",
  "code": "= tool_use_failed",
  "failed_generation": "string"
 }
}
```

### `stream_bad_enum` — HTTP 429

```json
{
 "error": {
  "message": "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing",
  "type": "= requests",
  "code": "= rate_limit_exceeded"
 }
}
```

### `stream_bad_enum` — HTTP 200

```json
{
 "events": {
  "error": 1
 },
 "data_types": {},
 "done_lines": 0,
 "comment_lines": 0,
 "errors": [
  {
   "message": "Tool choice is required, but model did not call a tool",
   "type": "= invalid_request_error",
   "code": "= tool_use_failed",
   "failed_generation": "string",
   "status_code": "integer"
  }
 ],
 "chunk_shapes": [
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "role": "= assistant",
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ],
   "x_groq": {
    "id": "string",
    "seed": "integer"
   }
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "reasoning": "string",
      "channel": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "error": {
    "message": "string",
    "type": "= invalid_request_error",
    "code": "= tool_use_failed",
    "failed_generation": "string",
    "status_code": "integer"
   }
  }
 ]
}
```

### `stream_cut_json` — HTTP 429

```json
{
 "error": {
  "message": "Rate limit reached for model `openai/gpt-oss-20b` in organization `org_…` service tier `on_demand` on requests per minute (RPM): Limit 10, Used 10, Requested 1. Please try again in 6s. Need more tokens? Upgrade to Dev Tier today at https://console.groq.com/settings/billing",
  "type": "= requests",
  "code": "= rate_limit_exceeded"
 }
}
```

### `stream_cut_json` — HTTP 200

```json
{
 "events": {
  "error": 1
 },
 "data_types": {},
 "done_lines": 0,
 "comment_lines": 0,
 "errors": [
  {
   "message": "Failed to generate JSON. Please adjust your prompt. See 'failed_generation' for more details.",
   "type": "= invalid_request_error",
   "code": "= json_validate_failed",
   "failed_generation": "string",
   "status_code": "integer"
  }
 ],
 "chunk_shapes": [
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "role": "= assistant",
      "content": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ],
   "x_groq": {
    "id": "string",
    "seed": "integer"
   }
  },
  {
   "id": "string",
   "object": "= chat.completion.chunk",
   "created": "integer",
   "model": "string",
   "system_fingerprint": "string",
   "choices": [
    {
     "index": "integer",
     "delta": {
      "reasoning": "string",
      "channel": "string"
     },
     "logprobs": null,
     "finish_reason": null
    }
   ]
  },
  {
   "error": {
    "message": "string",
    "type": "= invalid_request_error",
    "code": "= json_validate_failed",
    "failed_generation": "string",
    "status_code": "integer"
   }
  }
 ]
}
```

### `budget_over_maximum` — HTTP 400

```json
{
 "error": {
  "message": "`max_completion_tokens` must be less than or equal to `65536`, the maximum value for `max_completion_tokens` is less than the `context_window` for this model",
  "type": "= invalid_request_error",
  "param": "string"
 }
}
```

### `unknown_model` — HTTP 404

```json
{
 "error": {
  "message": "The model `openai/flightcheck-no-such-model` does not exist or you do not have access to it.",
  "type": "= invalid_request_error",
  "code": "= model_not_found"
 }
}
```

### `unknown_path` — HTTP 404

```json
{
 "error": {
  "message": "Unknown request URL: POST /openai/v1/flightcheck-no-such-path. Please check the URL for typos, or see the docs at https://console.groq.com/docs/",
  "type": "= invalid_request_error",
  "code": "= unknown_url"
 }
}
```

### `large_body` — HTTP 413

```json
{
 "error": {
  "message": "Request Entity Too Large",
  "type": "= invalid_request_error",
  "code": "= request_too_large"
 }
}
```

### `schema_strict_safeguard` — HTTP 200

```json
{
 "id": "string",
 "object": "= chat.completion",
 "created": "integer",
 "model": "string",
 "choices": [
  {
   "index": "integer",
   "message": {
    "role": "= assistant",
    "content": "string",
    "reasoning": "string"
   },
   "logprobs": null,
   "finish_reason": "= stop"
  }
 ],
 "usage": {
  "queue_time": "number",
  "prompt_tokens": "integer",
  "prompt_time": "number",
  "completion_tokens": "integer",
  "completion_time": "number",
  "total_tokens": "integer",
  "total_time": "number",
  "completion_tokens_details": {
   "reasoning_tokens": "integer"
  }
 },
 "usage_breakdown": null,
 "system_fingerprint": "string",
 "x_groq": {
  "id": "string",
  "seed": "integer"
 },
 "service_tier": "= on_demand"
}
```

### `browser_search_qwen` — HTTP 400

```json
{
 "error": {
  "message": "code=400, message=tools[0].type must be one of [function, mcp], type=invalid_request_error",
  "type": "= invalid_request_error"
 }
}
```

### `schema_llama` — HTTP 404

```json
{
 "error": {
  "message": "The model `llama-3.1-8b-instant` does not exist or you do not have access to it.",
  "type": "= invalid_request_error",
  "code": "= model_not_found"
 }
}
```

### `invalid_key` — HTTP 401

```json
{
 "error": {
  "message": "Invalid API Key",
  "type": "= invalid_request_error",
  "code": "= invalid_api_key"
 }
}
```
