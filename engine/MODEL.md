# Model review adapter
One explicitly selected task is sent to the OpenAI Responses API only with --allow-send and an operator-supplied model and OPENAI_API_KEY. A call may incur provider charges; no automatic calls or key setup. The input includes potentially sensitive task evidence: review it and obtain permission before sending. The model has no tools and receives a strict schema; local validation checks task identity, field bounds and evidence indices. Proposals do not authorize writes or establish facts.
```sh
python engine/model_review.py /private/action-queue.json --task-id TASK_ID --model MODEL_ID --allow-send
```
API reference: https://developers.openai.com/api/reference/resources/responses/methods/create . Unit checks cover no-consent, missing credentials and invalid evidence references. A live model response requires credentials and is not claimed by these tests.
