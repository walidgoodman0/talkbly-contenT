# talkbly-content

Images (`img/`) and posting schedule (`schedule.json`) for the Talkbly Instagram page.

## Publishing with PostZen

`scripts/postzen_publish.py` posts the schedule through the [PostZen](https://www.postzen.dev) REST API
(Python 3.9+, standard library only).

1. Connect the Talkbly Instagram (Business/Creator) account at https://app.postzen.dev.
2. Set the API key in the environment. Never commit it: `.env` is gitignored.
   ```sh
   export POSTZEN_API_KEY=pzn_live_...
   # optional, if more than one Instagram account is connected:
   export POSTZEN_ACCOUNT_ID=...
   ```
3. Run:
   ```sh
   python3 scripts/postzen_publish.py accounts                  # connected accounts + monthly usage
   python3 scripts/postzen_publish.py post D2-C2                # dry run: print the request
   python3 scripts/postzen_publish.py post D2-C2 --mode draft   # save as a PostZen draft
   python3 scripts/postzen_publish.py run --mode publish        # publish the row due now
   ```

`run` picks the row whose Damascus time is within the last hour, posts the 7-slide carousel,
then the story if the row has one. Each request sends an `x-request-id` derived from the row ID,
so re-running never posts twice. On the Free plan PostZen allows 20 posts per calendar month
(a carousel and a story count as 2); the script checks `/v1/usage` before publishing.
