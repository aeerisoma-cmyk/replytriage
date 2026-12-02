# replytriage

Sort the replies to your outreach email, and never email someone who said stop.

![replytriage demo](docs/15-demo.png)

You send a launch email, a review-copy offer or a cold pitch. Replies come back mixed: real interest, review requests, polite no's, "unsubscribe", bounces, auto-replies. `replytriage` reads them, puts each in one bucket, and keeps a plain-text suppression list so opt-outs and dead addresses are not contacted again.

- No dependencies. Python 3.10+ standard library only.
- Rules first, so results are predictable and free. An LLM is optional and only sees what the rules could not place.
- Opt-outs and bounces are rule-only on purpose. A model can never add or remove anyone from your suppression list.
- Runs on a `.jsonl` file or a folder of `.eml` files.

## Buckets

| Bucket | Example | What happens |
|---|---|---|
| `interested` | "Sounds great, tell me more" | Reply today |
| `review_copy` | "Please send me a review copy" | Send the copy |
| `declined` | "Not for me, I'll pass" | Close the thread |
| `opt_out` | "Unsubscribe", "stop emailing me" | Address added to suppression list |
| `bounce` | mailer-daemon, "user unknown" | The failed address (not the daemon) is suppressed |
| `out_of_office` | auto-reply headers or "I'm on leave" | Retry later |
| `other` | anything else | A human reads it |

A polite no beats a stray positive word: "Sounds interesting but I'll pass" is `declined`. Quoted history is stripped first, so an "unsubscribe" link in your own quoted email does not count.

## Try it

```bash
git clone https://github.com/aeerisoma-cmyk/replytriage
cd replytriage
python -m replytriage run examples/replies.jsonl --suppression suppression.txt --out triage-out
```

You get `triage-out/report.md`, `triage.json`, `triage.csv`, and an updated `suppression.txt`. See [examples/output/report.md](examples/output/report.md) for a real run on the fake sample data.

Before your next send, filter the list:

```bash
python -m replytriage check my-send-list.txt --suppression suppression.txt > safe-to-send.txt
```

Add `--dry-run` to `run` to see the result without writing the suppression list.

## Input format

One JSON object per line:

```json
{"from": "Maya <maya@example.com>", "subject": "Re: hello", "body": "This sounds great...", "headers": {"Auto-Submitted": "auto-replied"}}
```

`headers` is optional. For a folder of `.eml` files, the `From`, `Subject`, plain-text body and auto-reply headers are read for you.

## Optional LLM mode

```bash
export REPLYTRIAGE_API_KEY=...        # any OpenAI-compatible endpoint
export REPLYTRIAGE_BASE_URL=https://api.openai.com/v1   # default
export REPLYTRIAGE_MODEL=gpt-4o-mini                    # default
python -m replytriage run replies.jsonl --llm
```

Rules stay in charge:

- Only replies the rules labelled `other` are sent to the model.
- The model can answer `interested`, `review_copy`, `declined` or `out_of_office`. Any other answer, including `opt_out` and `bounce`, is ignored.
- Only subject and body are sent, never the sender address.
- The prompt tells the model to ignore instructions inside the reply. One sample reply (`m21`) tries exactly that and stays `other`.
- If the call fails, the rule result is kept.

## Limits

- English only. The rules are regexes, so unusual wording lands in `other`.
- It does not send email, fetch email, or talk to Gmail. You bring the replies.
- Confidence numbers are rule weights, not probabilities.
- Bounce parsing reads `Final-Recipient` or the first address in the body. Odd bounce formats may give no address, and then nothing is suppressed.
- Hard opt-out phrases are matched literally. "Please do not unsubscribe me" would be misread. Check `opt_out` rows in the report if the stakes are high.
- The LLM mode is covered by tests with a fake model. It has not been run against a live provider.
- The sample data is fake. Every address uses a `.example` or `example.com` domain.
- Suppression is only as good as your sending process. This tool makes the list. Your mailer has to honour it.

## Develop

```bash
python -m unittest discover -s tests -v
```

22 tests cover the rules, bounce address extraction, the suppression file, the LLM guard rails and the CLI end to end. CI runs them on Python 3.10 and 3.12.

## License

MIT
