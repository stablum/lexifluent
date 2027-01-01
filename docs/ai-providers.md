# AI providers

Provider profiles, provider orders for text and transcription, adaptive routing, profile tests and supported services. Back to the [README](../README.md).

The **AI providers** tab opens without a profile or API key. On the first
visit it shows a loading message. If the editor cannot open, the tab
[explains the problem](library.md#when-something-goes-wrong) and offers **Try again**.

Local Whisper handles speech recognition until you list an account under
[**Transcription**](#transcription-order). Translation, review, chapters,
vocabulary and AI-generated exercises need a text provider. The video
warning for missing setup offers **Configure AI providers…**.

1. In **Provider profiles**, choose **Add profile…** and enter a name and a
   provider. Most providers require an API key. Cloudflare needs your account
   ID and an API token with Workers AI access. Saving a profile makes it
   available for selection. It does not add it to an order automatically.
2. In **Text provider order**, start with **Default for text**. Use **Add to
   order** for each profile you want. Select a row and use **Move up** or
   **Move down** to change initial priority. **Remove** takes it out of that order.
   **Remove profile** deletes the account from all orders when you save.
3. For a different order just for exercises, choose **Practice**, uncheck
   **Use default order** and edit the copy. For example, put Workers AI first
   and **[Free] z-ai/glm-5.3:free** second. Remove paid entries for free-only
   use. The task menu marks independent orders **Custom**. Check **Use
   default order** again to follow future changes to the default. Translation,
   translation review, transcription review, chapters and vocabulary each
   have the same option. Sentence and verb exercises use **Practice** for
   both preparation and correction, including repairs to the feedback.
   Later enrichment of historical corrections uses **Vocabulary**.
4. To transcribe in the cloud, use **Add to order** under **Transcription**.
   Several accounts can [take turns](#transcription-order).
5. Choose **Save** to apply changes to new work across all language pairs.
   **Cancel** restores saved choices. The status beside **Save** shows
   progress and confirms storage. A failed save keeps the draft for retry.

**OpenAI · .env** appears alongside named profiles when Lexifluent finds
`OPENAI_API_KEY` in the environment or project `.env`. You can test it and
place it anywhere in an order. Change the key at its source. Lexifluent
never copies it into the profile store. Existing orders keep their starting priority
on upgrade, including automatic OpenAI use for previously unconfigured
installations with a key. An explicitly emptied order disables text requests
for that selection, even if an environment key is present.

Saved choices that the installed version cannot use do not stop Lexifluent
from opening. This can happen after a downgrade or when an update removes a
model. Unknown providers, tasks and missing profiles are skipped, and an
unavailable Whisper model or device returns to its default. If no listed
account can transcribe any more, Lexifluent uses local Whisper. A text
order left empty stays disabled and never switches to another account. The
diagnostic log names the skipped choices. The saved record stays unchanged
until you next choose **Save**.

### Adaptive text routing

The saved order is the starting preference for desktop jobs, background
preparation and CLI runs with `--library-ai`. Only listed profiles can receive
the text. A single profile stays pinned, but its results count as soon as you
add another. With several profiles, Lexifluent learns separately for each
task, even when two tasks inherit the same order. The saved order and the
model list used to identify reusable work stay stable.

Keep the profiles you want to compete next to one another. Free OpenRouter
variants, Workers Free models, direct ModelScope quota models, the free
**Z.ai** Flash models and **Groq** form one group. Other profiles, including
every **SambaNova** model, form a separate group. Groq is treated as free-tier
eligible regardless of account plan. Check your plan before adding it. Listed
accounts may receive the same text and use quota or incur charges. Keep paid
profiles out of the list for free-only use. A later group can take over on quota
or payment limits (HTTP 429 or 402).

- Lexifluent ranks each available profile by its last 12 attempts for that
  task. For exercise batches it learns separately by exercise, language pair
  and stage. A rejected Word order draft does not affect the model's
  score for reviewing those exercises. Draft approval rates are for
  comparison only. A success costs up to 45 seconds of adjusted time. HTTP 429
  counts as 20 seconds because its cooldown already applies. Other failures count
  as 60 seconds, and a new profile starts with one 5-second estimate.
  Time is adjusted for input length, so a profile that received larger batches
  does not look slower. The adjustment compares each request with the task's
  median size and assumes half of a typical request's time is fixed overhead.
  Each newer result reduces the weight of older results by 30%. Most of the
  weight (90%) halves every ten minutes. The remaining 10% halves daily,
  retaining a weak preference overnight. Lower scores win. Saved order breaks close calls
  and concurrent work adds five seconds per active request in this process.
- Availability also matters across tasks. If a free-tier profile's two most
  recent attempts both returned HTTP 429 or failed without a status after
  at least 25 seconds, Lexifluent tries other available profiles in the
  same group first. Both failures must be within the last two minutes.
  The profile stays available as a fallback once any server cooldown ends.
  A successful request immediately ends this temporary preference.
- After nine attempts or ten minutes of lighter use, the next real job can
  revisit the least recently tried idle profile. A successful recheck cuts
  the weight of pre-recovery history by 90%. There are no scheduled test
  calls. The router measures request outcomes, including malformed replies
  caught by the provider client. It cannot judge linguistic quality.
- An exercise correction also counts as a failure when Lexifluent's own checks
  refuse it, for example because the feedback contradicts itself or the model
  is uncertain. This applies to every model that replied for that answer, however
  quickly. **Retry correction** then prefers another profile in the same group,
  such as one you have just added to the order.
- HTTP 403 temporarily excludes the denied profile and retries within its
  group. For example, if ModelScope hits a limit and both Groq models deny
  access, preparation can continue on a listed free OpenRouter model.
  Network errors, HTTP 408 and common server failures can also switch
  between free-tier profiles. During timed practice preparation and
  correction, a malformed response can trigger one format retry on another
  available free-tier profile within the same time budget. That retry cannot
  reach a paid group. A single selected profile stays pinned. Authentication
  failures (HTTP 401) and explicit chat content filters stop the request.
  Workers AI receives a simplified grammar for strings that combine a pattern
  with length limits. Lexifluent still checks both constraints locally.

Queued exercise corrections have an HTTP time budget of
90 seconds per answer, shared across grading and follow-up checks. Exercise
preparation allows up to 90 seconds for each generation or review request,
including time spent switching providers. A full round can take several
requests. GLM-5.3 Free uses low reasoning effort during preparation unless the profile overrides it.
For both corrections and preparation, a slow free-tier request can move
to another available profile in its group after 25 seconds. If all its
available backups have the recent failures described above, the one
remaining responsive profile gets up to 50 seconds within the same budget. A timeout
alone never unlocks the paid group. An abandoned request may still consume provider quota.
Saved answers and approved questions remain available for retry.
[Transcription](#transcription-order) has its own order. Configure voices for
speech synthesis in **Practice → Configure voices**.

Workers skip limited profiles until the server's Retry-After time, given
in whole or fractional seconds or as an HTTP date.
OpenRouter's daily free-model limit can also supply a reset timestamp
inside the error response. An explicit Workers Free daily exhaustion
message uses midnight UTC.
Without a reset hint, the wait is one minute for 429 or 15 minutes for 402
or 403. When every eligible profile is blocked, exercise preparation waits
for the first one to recover, for up to three minutes per request. It fails
at once if no profile recovers in that time, for example after a daily
allowance ran out. This needs at least two profiles in the order. Corrections
[try again later](#when-a-correction-fails), and transcription
[waits longer](#transcription-order). Other tasks fail without waiting.
The desktop app and CLI share recent results and cooldowns across restarts in
`library/ai-routing.sqlite3` under the output root. It stores a profile
fingerprint, task, input length, timing, outcome, cooldown and recheck flag. Prompts,
replies and keys stay out of this journal. Scores are rebuilt from those
observations on demand. The journal keeps up to 12 results per task and
profile for seven days, pruning on writes and retaining longer active cooldowns.
Usage tracking records the provider and model that handled each attempt.

### Transcription order

While the **Transcription** order is empty, local Whisper transcribes on this
computer, and the section shows its model and its CPU or NVIDIA CUDA device.
Use **Add to order** to list Groq, Cloudflare Workers AI or OpenRouter profiles
instead. Remove them all to return to local Whisper. The account selected before
0.9.10 becomes the first entry on upgrade. Lexifluent never adds another one by
itself, because every listed account may receive the audio.

Hosted Whisper uploads the extracted audio in clips of about four minutes and
picks an account for each clip with the same ranking as
[text](#adaptive-text-routing). An account's transcription results and limits
count separately from its text model.

- After a usage limit or a payment error (HTTP 429 or 402), the next account
  takes the clip.
- After an outage, a denied request (HTTP 403) or a reply without usable
  subtitle timings, only another free-tier account in the same group takes it.
  A refused key (HTTP 401) stops the job.
- If every account is limited, the job waits for the first one to recover, for
  up to ten minutes per clip. The video row shows when the next try is due. This
  also works with a single account. If the limit lasts longer, for example
  because a daily allowance ran out, the job fails without waiting for it.
- Completed clips are saved until the primary SRT is ready. A retry continues
  after the last one for unchanged audio and language, even with another account.

OpenRouter always charges for transcription, also on a profile with a free text
model. Its entry says **[Paid]**. Place it last to use it only after the free
accounts reach their limits, or leave it out. Limits belong to the account, so
two profiles of the same Groq or Cloudflare account do not add quota.

### When a correction fails

If an outage, a timeout or a usage limit stops the correction of an exercise,
your answer stays saved and Lexifluent tries again by itself: after 1 minute,
5 minutes, 30 minutes and 2 hours. If the provider asks for a longer wait, for
example until a daily limit resets, the next try waits for that. The question
and its marker in the question list show when the next try is due. The schedule
survives a restart, and other answers are corrected in the meantime. Saving a
different text provider order starts the waiting corrections at once.

**Retry correction** appears when waiting cannot help: after the last automatic
try, if a provider refuses your key or account, or if Lexifluent's own checks
refuse the correction. A panel above the question then explains the reason. A
refused correction never repeats by itself, because each new request can use quota.

### Testing a profile

Select a profile and click the **Test** button bearing its name. For accounts
that support multiple jobs, choose text generation or transcription beside
the button. The sample and result appear in place. In **Add profile…** or
**Edit profile…**, **Run test** checks the current model and key before
saving, even before you name the profile. A test contacts only that profile
and leaves provider selections and stored credentials unchanged.

- Text generation requests a short `OK` reply from the configured model.
- Hosted transcription sends one second of generated silence and checks
  for a valid transcription response. No microphone or library media is used.
- Speechify and Cartesia check access to the voice catalog. To check a
  particular voice, use **Practice → Configure voices**.

The test runs in the background. Text and transcription requests can use
provider quota or incur charges. The result applies to the selected role.
A successful test does not save the profile. Choose **Save** to keep changes.

A failed test says what to check, such as the key or the credit of the account.
The status code, such as HTTP 401, is in the **Activity trace**.

If OpenRouter reports a temporarily overloaded model host (HTTP 429),
the test shows the suggested wait when available. This can happen even with
unused daily quota. Retry later or edit the profile and select
**[Free] openrouter/free** to let OpenRouter pick an available free model.
The test always targets the chosen profile, even when backups are configured.

In **Add profile…** or **Edit profile…**, choose **Compare providers…** beside
the provider selector to see which jobs each API supports, free allowances,
card and account requirements, and links to current plan details.

| Provider | Transcription | Translation, review, chapters, vocabulary, and practice | Practice speech |
| --- | --- | --- | --- |
| OpenAI | — | GPT-6 Luna by default, selectable | — |
| Claude subscription | — | Claude Haiku 5.5 by default, selectable | — |
| FreeModel | — | GPT-6 Luna by default, selectable | — |
| OpenRouter | Hosted Whisper Large v3 Turbo, paid | GLM-5.3 Free by default, selectable free and paid models | — |
| ModelScope | — | Qwen 3.8 27B by default, selectable | — |
| Groq | Hosted Whisper Large v3 Turbo | Qwen 3.8 27B by default, selectable | — |
| Z.ai | — | GLM-4.7-Flash by default, GLM-4.5-Flash selectable | — |
| SambaNova | — | GPT-OSS 120B by default, selectable | — |
| Cloudflare Workers AI | Hosted Whisper Large v3 Turbo | Gemma 4 26B A4B by default, selectable Workers Free models | — |
| Speechify | — | — | Simba 3.5 |
| Cartesia | — | — | Sonic 3.6 |

For **OpenRouter**, create an [OpenRouter API key](https://openrouter.ai/settings/keys),
add an **OpenRouter** profile in **AI providers**, then use **Add to order** under
**Text provider order** and click **Save**. CLI runs use this
selection with `--library-ai`. New profiles suggest `z-ai/glm-5.3:free`.
Existing 0.7.109 profiles retain their paid `~openai/gpt-luna-latest` route.
Edit those profiles to switch to a free model.

For **Z.ai**, create an [API key](https://z.ai/manage-apikey/apikey-list) and
choose **AI providers → Add profile… → Z.ai**. Choose **Run test** to check the
key, add the profile to **Text provider order** and **Save**. Only GLM-4.7-Flash
and GLM-4.5-Flash are offered, because Z.ai's [price list](https://docs.z.ai/guides/overview/pricing)
marks them free. Its other models need a balance. Z.ai does not publish limits
for the free models. Your [account page](https://z.ai/manage-apikey/rate-limits)
shows them. Exercise preparation sends at most two requests at a time to each
model, because more were refused in a trial. Further exercises wait their turn.
**Automatic** turns thinking off for faster exercises. Replies are
checked against the expected format on your computer. If a test reports an
overloaded model host, the free model is busy for everyone. Try again later or
select the other one.

For **SambaNova**, create a [SambaCloud API key](https://cloud.sambanova.ai/apis)
and choose **AI providers → Add profile… → SambaNova**. Select a model and
**Thinking effort**, then choose **Run test** to check the draft. Add the
profile to **Text provider order** and **Save**. The CLI uses the same order
with `--library-ai`. **Automatic** leaves reasoning to SambaNova.

| SambaNova model | Thinking effort in addition to Automatic |
| --- | --- |
| `gpt-oss-120b` (default) | low, medium, high |
| `gemma-4-31B-it` | off, on |
| `GLM-5.3` | low, high, max |
| `MiniMax-M3.1-Flash` | low, medium, high, xhigh, max |

The picker checks the [public catalog](https://api.sambanova.ai/v1/models)
without sending a key and keeps built-in suggestions if offline. SambaNova
lists these as [preview models](https://docs.sambanova.ai/docs/en/models/sambacloud-models).
Every SambaNova model is marked **[Paid]**. The API rejects requests with
**HTTP 402** (`PAYMENT_METHOD_REQUIRED`) until you add a payment method on the
[billing page](https://cloud.sambanova.ai/plans/billing), even for models that
its [rate limits](https://docs.sambanova.ai/docs/en/models/rate-limits) page
lists under a free tier. Requests can then incur charges, including tests, which
allow up to 2,048 output tokens for automatic reasoning.

Choose **ModelScope (.ai)** for an [international token](https://modelscope.ai/my/myaccesstoken)
or **ModelScope (.cn)** for a [Chinese site token](https://modelscope.cn/my/myaccesstoken).
Existing profiles stay on .cn until you change them. The app never tries your
token on the other site automatically. For HTTP 401, check the selected site.
If HTTP 403 asks you to bind an account, [link Alibaba Cloud](https://modelscope.ai/my/settings/account)
even if your email is verified.

The list loads recognized chat models from the selected public catalog without
sending a token. **[Free quota]** marks direct ModelScope routes that consume
account credits. The label does not check your balance or eligibility.
Commercial provider routes such as `:DashScope` use external billing and are
marked **[Paid]** if already saved. The picker only discovers direct routes.

In **AI providers → Edit profile**, choose **Thinking effort** below the text
model when it supports a known control. **Automatic** keeps the task or provider
default, including low for Claude Code and thinking off for Workers AI and Z.ai.
OpenRouter choices come from model metadata. Some models offer only on/off.
An explicit choice applies to new requests, including profile tests and
background preparation. Each fallback uses its own profile. Changing effort
changes the cache identity for generated work. Higher levels may increase
latency and consume more tokens. **Run test** checks the selected route before
saving. An explicit thinking level can raise the test output cap to 2,048 tokens.

Groq, OpenAI and FreeModel show built-in text suggestions immediately. Enter a key
or reuse the saved key and click **Refresh models** to list matching account
models (Groq Qwen, GPT-OSS and Llama, or GPT-5/6 text models on the Responses
API). This sends the key to that provider’s models endpoint without generating
text. FreeModel needs `models:read`. Suggestions may be unavailable on your plan.
Use **Test** to check the selected model. Claude subscription profiles also
offer the Sonnet and Opus aliases through Claude Code. Audio choices are independent.

If Groq reports **HTTP 403** with the plain-text message **error code: 1010**,
Cloudflare rejected the HTTP client signature before Groq could check the
API key. Update to 0.8.21 or later. Provider requests and model catalog
downloads now identify Lexifluent by name, version and public project URL.
Use **Refresh models** to check account access without generating text.
A 403 with a different response can have another cause, such as a model
permission restriction.

Groq can return **HTTP 400** with code **`json_validate_failed`** when
its model produces an answer outside the requested schema. Lexifluent treats
this as invalid output. Word order can then replace the rejected batch
within its normal preparation budget. Other HTTP 400 errors still surface.

In the profile editor, type part of a name in **Text model** and select a
match. The OpenRouter list starts with [free variants](https://openrouter.ai/collections/free-models/)
and the [free router](https://openrouter.ai/openrouter/free/). These carry
**[Free]** and send zero maximum prompt, completion and request prices.
**Include paid models** also shows **[Paid]** options and separate zero-price
entries that may require funding. Checking the box alone does not select a
paid model. Text models without native structured output receive a schema in
the prompt, with local validation. Quality and endpoint availability vary.

The Cloudflare list cross-checks the [active catalog](https://developers.cloudflare.com/workers-ai/models/)
against [Neuron pricing and paid-only restrictions](https://developers.cloudflare.com/workers-ai/platform/pricing/).
**[Workers Free]** means eligible for the shared free allowance. A paid
Cloudflare account can bill overages before returning a quota error.
For card-free use, stay on Workers Free and select only free OpenRouter routes.

Both lists load in the background without API keys or inference. Opening the
editor reuses successful results for up to one hour. **Refresh models** checks
again immediately. A failed refresh or delisting leaves the saved ID intact
and shows a warning. A model change applies when you save the profile page.

For **Claude subscription**, install the current
[native Claude Code CLI](https://code.claude.com/docs/en/setup) and run
`claude auth login` in a terminal. Choose your
paid Claude account in the browser. Add a **Claude subscription** profile,
add it to **Text provider order**, and click **Save**.
The profile uses the current local Claude Code sign-in and shares its
[subscription usage limits](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).
Lexifluent sends each text request in a fresh Claude Code session with tools
and session history disabled. For CLI runs, use `--library-ai` to select the
same saved profile.

Add **OpenAI · .env** to a text order to use `OPENAI_API_KEY` from the environment or `.env` file.
Whisper's local audio verification is available with local transcription.
With hosted Whisper, transcript review still checks the text, abstains
from corrections that require audio confirmation and cannot
[hear unclear lines again](subtitle-pipeline.md#hearing-unclear-lines-again).

Neighboring clips sent to hosted Whisper share about five seconds, so that both
hear the speech around a cut. Lexifluent compares their words there and keeps
the shared speech once, even if a clip misheard a word at its edge. A sentence
that only one of them caught stays as well. If the words differ too much to
compare, each clip decides about its own side of the cut. Long hosted segments are split
at phrase boundaries into up to two lines before review and translation.
Internal split times are estimated within the original segment. Cue
compaction also keeps merged cues within two lines. Provider limits and billing
follow each account's plan. When Workers AI is in a task's order, Lexifluent
plans compatible batches before choosing the provider.
Transcription review uses at most six cues per request and translation uses at most 12.
A malformed or incomplete review reply is retried in two smaller groups.
After confirming cue coverage, Lexifluent discards malformed suggestions
and independently verifies eligible edits. If verification returns malformed
or incomplete verdicts, the original cue text is kept.
Gemma requests use a named JSON Schema with thinking disabled. Lexifluent
inlines nested schema definitions before sending them to Workers AI. If the
service rejects the grammar with an error such as HTTP 400 / 8007, Lexifluent
requests a JSON object with the schema in the prompt. It retries an invalid
structured reply once as a named function result. Every reply must pass the
original schema locally. Authentication errors are reported directly.
Word and sentence batches constrain response counts and target IDs before
generation. The quiz still sends well-formed questions for independent review
when other questions in the batch have invalid choices.
Request waits are capped before work returns to the queue. After the two
standard corrections, Workers AI confirms persistent translation findings
against exact cue evidence. Confirmed findings get one source-first repair in
small spans. The app checks revised cues and their neighbors again before saving
the chunk. Each cue can preserve an unfinished phrase from the source.

Profile names, provider choices, and active selections are shared across
language pairs in the app-wide SQLite settings. API keys are held by the
system credential store through `keyring`, such as Windows Credential Locker
or Secret Service on Linux. Catalog backups contain references to the keys.
Starting with 0.8.5, new and replacement keys use **lexifluent AI profiles**.
Existing keys under **yt-whisper-subs AI profiles** still work. Reading or
testing a profile leaves its key in place. To update the label, re-enter
the key in **Edit profile…** and save. This does not change the separate
**OpenAI · .env** source.

After moving to another account or machine, edit the profile and re-enter
its key in the local credential store. The desktop launcher supports Windows and Linux. Direct CLI invocations continue to use their CLI options and
environment credentials.
