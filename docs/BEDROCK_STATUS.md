# Bedrock status: diagnosis (18 Dec 2026)

## ROOT CAUSE (confirmed by Susan in the Service Quotas console, 18 Dec)
The new account's Bedrock quotas for Amazon Nova Lite in ap-south-1 are **0**, and two of them cannot
be adjusted from the console:

| Quota | Code | Value | Adjustable |
|---|---|---|---|
| Cross-region model inference requests per minute (Nova Lite) | L-89F8391A | 0 | **No** |
| Model invocation max tokens per day (Nova Lite) | L-45E0AD92 | 0 | **No** |
| Tokens per minute (Nova Lite) | (console) | 0 | Yes: increase requested |

- **Done by Susan:** a TPM increase request through Service Quotas, and a support case for the
  non-adjustable quotas.
- **Explains the 400 "Operation not allowed":** a zero quota gives that error, not a 429.
- **The 15:43 call** most likely got through before the new-account limits applied.
- **Decision:** Sat 19 Dec, 10:00 IST. Contingency B (docs/CONTINGENCY.md) is prepared; extraction
  starts only on Susan's "go B", unless support restores the quotas first.

The diagnosis below was written before the quota values were known. Its conclusion (account-level,
not IAM, not a wrong ID) still holds.

Account 012750757464, IAM user `snowbound-cli`, region ap-south-1, Free plan (ACTIVE, $120 credits).

## Timeline
- 15:43 IST: go_live step 3. Nova Lite (`apac.amazon.nova-lite-v1:0`) answered one extraction call
  (1,426 input / 136 output tokens).
- From about 15:47 IST: **every** model is refused, the one that worked included.

## One call per model ID (no retries), ~18:00 IST

| Model ID | Exception | HTTP | Code | Message |
|---|---|---|---|---|
| apac.amazon.nova-lite-v1:0 (cross-region profile) | ClientError | 400 | ValidationException | Operation not allowed |
| amazon.nova-lite-v1:0 (in-region) | ClientError | 400 | ValidationException | Operation not allowed |
| apac.amazon.nova-micro-v1:0 | ClientError | 400 | ValidationException | Operation not allowed |
| amazon.nova-micro-v1:0 | ClientError | 400 | ValidationException | Operation not allowed |
| apac.amazon.nova-pro-v1:0, global.amazon.nova-2-lite-v1:0 (earlier) | ClientError | 400 | ValidationException | Operation not allowed |
| in./global.anthropic.claude-haiku-5-5 (Converse, earlier) | ClientError | 400 | ValidationException | Operation not allowed |
| anthropic.claude-haiku-5-5 (Mantle, go_live) | NotFoundError | 404 | — | — |

Request IDs for the four calls above (for a support case): a888ea42-4a01-4fc6-be79-d0b2597b33a5,
5881cf49-bbf9-46ea-a536-6a0680a2f8e1, 94c34696-0658-4680-81d1-a7c235bf4be2,
4081d7dd-50cd-4111-820f-2baa7c27ef35.

`bedrock get-foundation-model-availability --model-id amazon.nova-lite-v1:0` returns:
`agreementAvailability AVAILABLE, entitlementAvailability AVAILABLE, regionAvailability AVAILABLE,
authorizationStatus NOT_AUTHORIZED`.

## What it is not
- **Not IAM permissions.** The user has `AmazonBedrockFullAccess` attached. A permissions problem would
  return `AccessDeniedException` (HTTP 403), not a 400.
- **Not throttling.** Throttling returns `ThrottlingException` (HTTP 429, "Too many requests"), and
  we got none. (Correction: it *is* a quota, set to 0 for new accounts, which Bedrock reports as
  400 "Operation not allowed". See ROOT CAUSE.)
- **Not a wrong model or profile ID.** The same IDs are listed ACTIVE by `list-inference-profiles` and
  `list-foundation-models`. The in-region and cross-region IDs fail identically. Nova Lite worked with
  the same ID at 15:43.
- **Not ResourceNotFound.**
- **Not the cross-region profile.** The in-region `amazon.nova-lite-v1:0` fails the same way, so the
  "apac. needs access in every destination region" explanation does not apply.

## What it most likely is (superseded by ROOT CAUSE above)
An **account-level block on Bedrock inference**. The evidence:
- every model and every ID fails at once;
- IAM allows the call;
- the availability API says `NOT_AUTHORIZED` even though agreement, entitlement and region are all
  AVAILABLE.

New accounts can be restricted from Bedrock inference (often with 0 on-demand quotas), and this one
went from working to blocked within minutes of its first call. I could not read the quota values: the
CLI user has no `servicequotas:ListServiceQuotas` permission. Check them in the console (below). Only
AWS Support can confirm the exact cause.

## What Susan does (console; about 5 minutes)

**1. Look at the quotas.** Service Quotas console → region **Asia Pacific (Mumbai)** → AWS services →
**Amazon Bedrock** → search `Nova Lite`. Note the "Applied account-level quota value" of:
- `On-demand model inference requests per minute for Amazon Nova Lite`
- `On-demand model inference tokens per minute for Amazon Nova Lite`
- `Cross-region model inference requests per minute for Amazon Nova Lite` (and the tokens-per-minute one)

These names are what the console search shows for Bedrock model quotas; match them by their
"Nova Lite" + "requests/tokens per minute" wording. If any value is 0, that alone explains the block.

**2. Open a free support case.** Support Center → Create case → **Account and billing** → Service:
*Account* → Category: *Other account issues*. Paste:

> Subject: Amazon Bedrock inference blocked on new Free-plan account ("Operation not allowed")
>
> Account 012750757464, region ap-south-1 (Mumbai), Free plan. Amazon Bedrock Converse/InvokeModel
> calls to Amazon Nova Lite and Nova Micro (both amazon.nova-lite-v1:0 and apac.amazon.nova-lite-v1:0)
> return HTTP 400 ValidationException "Operation not allowed". One call to Nova Lite succeeded on
> 18 Dec 2026 at 10:13 UTC; every call since about 10:17 UTC fails. The IAM user has
> AmazonBedrockFullAccess. GetFoundationModelAvailability reports authorizationStatus NOT_AUTHORIZED
> with agreement, entitlement and region all AVAILABLE. Example request IDs:
> a888ea42-4a01-4fc6-be79-d0b2597b33a5, 5881cf49-bbf9-46ea-a536-6a0680a2f8e1.
> Please lift the restriction on Bedrock on-demand inference for this account in ap-south-1. Expected
> usage is very small: about 50 calls of ~2,000 tokens each for a hackathon project (well under $1).
> If on-demand quotas for Amazon Nova Lite are 0, please raise them to the default.

If step 1 shows a quota at 0, also click **Request increase at account level** on that quota. This is
free; it is the same request through the quota page.

## Decision
- Logged in DECISIONS.md.
- Deploy goes ahead without Bedrock (`go_live.ps1 -Skip transcribe,extract`).
- The operator flow shows "model unavailable" without crashing (contingency A, already in place).
- Contingency B (a local model) is prepared but runs only on Susan's "go B".
