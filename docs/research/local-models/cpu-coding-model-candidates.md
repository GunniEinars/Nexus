# CPU-only local coding model: candidate check (LAI §7)

Read date for every source: **2026-12-05**. Scope: bounded desk research (about 45 minutes), owner mandate
`docs/product/mandates/2026-12-05-LAI-scalable-local-ai-architecture.md` §7. Nothing was downloaded, installed or
run. Third-party pages were treated as untrusted data (POL2). Most facts come from Hugging Face model cards, the
HF API file trees (`/api/models/<repo>/tree/main`, which give exact byte sizes and LFS sha256), and Ollama and
LM Studio catalog pages. Those pages were read through a summarising fetch tool, so treat quoted numbers as
transcribed, not byte-checked.

Labels: **V** = verified from the source named (publisher card, API, docs, code release note). **C** = vendor
claim, not reproduced. **I** = my inference. **3P** = third-party report.

## Workstation constraints that decide the ranking

- CPU-only (Intel, AVX2/AVX-VNNI, 14 logical CPUs), 32 GB RAM with about 13–20 GB free. LM Studio 0.4.30
  (llama.cpp CPU engine 2.86.0) and Ollama 0.40.16 (from the brief).
- Kilo CLI 7.8.40 sends a first prompt of about 21,000 tokens and needs OpenAI `tool_calls`.
- Measured prefill: qwen3 4B Q4_K_M runs at about 27 tok/s at 32k context. **I:** that makes a cold 21k prefill
  about 13 minutes for a ~4B dense model, about 26–30 minutes for an 8–9B dense model, and roughly 5 minutes for a
  model with about 1.5B active parameters. These figures scale prefill by active parameters and ignore
  attention-cost differences. None of them was measured.
- **Prefix-cache reuse matters as much as raw prefill speed.** After the first turn, a plain transformer reuses
  the KV cache for the unchanged prefix, so only new tokens are processed. **Hybrid/recurrent models**
  (Gated DeltaNet in Qwen3.5 and in MiMo, which is built on Qwen3.5; the conv layers in LFM2.5) can only resume
  from saved *checkpoints*. Older llama.cpp builds re-processed the whole prompt on every turn and logged
  "forcing full prompt re-processing … hybrid/recurrent memory". **V:** llama.cpp issue #22384 (closed, Apr 2026)
  fixed checkpoint restore for DeltaNet/Mamba models. The reporter measured a turn-2 re-prefill falling from
  12,146 tokens to 31 tokens (https://github.com/ggml-org/llama.cpp/issues/22384). **3P:** later notes say the
  mitigation is partial and the rendered prefix must stay byte-stable
  (https://www.vincentschmalbach.com/why-llamacpp-reprocesses-the-whole-prompt-after-every-tool-call-and-how-to-keep-the-kv-cache-warm/,
  2026-11-10). **Unknown:** which llama.cpp build LM Studio engine 2.86.0 contains. This is the single biggest
  open risk for any hybrid candidate, and the first thing to check after the download.

## Owner-named candidates

### 1. XiaomiMiMo/MiMo-V2.6-Distill-Qwen-9B

| Item | Finding | Label |
|---|---|---|
| Repo / publisher | Exists, https://huggingface.co/XiaomiMiMo/MiMo-V2.6-Distill-Qwen-9B. XiaomiMiMo org; the card gives mimo-legal@xiaomi.com and https://mimo.xiaomi.com/. Separate release announcement not opened | V (card); I (org authenticity) |
| Licence | MIT | V (card) |
| Params / arch | 9B. "Supervised fine-tuning of Qwen3.5-9B on MiMo-generated data" (77.4B tokens). So it is a Qwen3.5 hybrid (Gated DeltaNet + full attention) VLM, not a distillation of a MiMo MoE into a new architecture | V (card); I (hybrid arch inherited) |
| Context | Not stated on the card; the base Qwen3.5 family is 262,144 | V (absent); I |
| Tool calling | Card documents no tool parser (SGLang example uses `--reasoning-parser mimo` only). bartowski's card shows the ChatML template, with tools in the system prompt. **I:** it inherits Qwen3.5's Qwen3-Coder XML `<tool_call><function=…>` format | V (absent); I |
| Thinking | `chat_template_kwargs: {"enable_thinking": true}` | V (card) |
| Vision | Yes (image-text-to-text; mmproj files exist) | V |
| GGUF | `bartowski/MiMo-V2.6-Distill-Qwen-9B-GGUF` / `MiMo-V2.6-Distill-Qwen-9B-Q4_K_M.gguf`, 5,841,049,120 B, sha256 `4bca6f18c73f72270c7a20c2ea2bea581de8246e318714277120369d34048c81`, quantized with llama.cpp b10964. `ggml-org/MiMo-V2.6-Distill-Qwen-9B-GGUF` has only Q8_0 (9.53 GB, above the size budget) | V (HF API tree + card) |
| Catalogs | Ollama library `mimo-v2.6` (no namespace) is described as this model. LM Studio catalog not checked | V (ollama.com search); not checked |
| Claimed benchmarks | SWE-bench Verified 61.1; SWE Pro 44.6 (vs 32.0 for Qwen3.5-9B); Terminal Bench 37.1; Toolathlon 35.2; AutomationBench 30.3 (vs 5.0) | C |
| Fit | Strongest *claimed* coding numbers among models under 7 GB. But it has 9B dense-active parameters (about 29 min cold prefill, I) and a hybrid cache (re-prefill risk) | I |

### 2. Qwen/Qwen3.5-4B

| Item | Finding | Label |
|---|---|---|
| Repo / publisher | Exists, https://huggingface.co/Qwen/Qwen3.5-4B (official Qwen org). Release Feb/Mar 2026 | V (card); 3P date (Artificial Analysis 2026-03-05) |
| Licence | Apache-2.0 | V |
| Params / arch | 4B. `Qwen3_5ForConditionalGeneration`, 32 layers, hidden size 2560, `full_attention_interval` 4 (3 Gated-DeltaNet linear layers per full-attention layer), tied embeddings. **Dense, not MoE.** The card's "sparse MoE" sentence describes the family; config.json has no expert fields | V (config.json); I (dense) |
| Context | 262,144 native; YaRN to about 1.01M | V (card/config) |
| Tool calling | Qwen3-Coder XML (`--tool-call-parser qwen3_coder` in vLLM/SGLang) | V (card) |
| llama.cpp / LM Studio / Ollama parsing | llama.cpp has an XML tool-call parser (`common/chat-parser-xml-toolcall.cpp`) used for the Qwen3-Coder format with `--jinja` (3P mirrors of source). LM Studio catalog lists Qwen3.5 with "tool use, vision input, and reasoning". **Ollama:** issue #14493 (opened 2026-02-27, still open) reports Qwen3.5 tool calling routed to the Hermes JSON parser, plus tool calls inside unclosed `<think>`. Users still saw it in Aug–Sep 2026 | V (LM Studio page, Ollama issue); 3P (llama.cpp source mirror) |
| Thinking | On by default; `enable_thinking: false` via chat-template kwargs | V (card) |
| Vision | Yes (24-layer vision tower; mmproj needed only for images) | V (config) |
| GGUF | `lmstudio-community/Qwen3.5-4B-GGUF` / `Qwen3.5-4B-Q4_K_M.gguf`, **2,707,513,696 B**, sha256 `25082a7dd3776cc3c741c6347d3bd04523f05796607b3fbc32fa3a25dfa1418c`. "Provided by LM Studio team", llama.cpp b8185. Alternatives: `unsloth/Qwen3.5-4B-GGUF`, `ggml-org/Qwen3.5-4B-GGUF`, `bartowski/Qwen_Qwen3.5-4B-GGUF` | V (HF API tree + card) |
| Catalogs | LM Studio `lmstudio.ai/models/qwen3.5` lists 4B (3.75 GB). Ollama library `qwen3.5:4b` (3.3–4.0 GB) carries tools/thinking/vision badges | V |
| Claimed benchmarks | BFCL-V4 50.3; TAU2-Bench 79.9; LiveCodeBench v6 55.8. No SWE-bench figure for 4B on the card | C |
| Fit | Fewest active parameters of any credible tool-calling model checked: about half the prefill cost of 8–9B models (I). The DeltaNet layers also avoid quadratic attention cost in 3/4 of layers (I). Hybrid cache is the risk | I |

### 3. IFM/K2-Horizon-7B

| Item | Finding | Label |
|---|---|---|
| Repo / publisher | Exists, https://huggingface.co/IFM/K2-Horizon-7B. IFM = Institute of Foundation Models, launched by MBZUAI in May 2025 (LLM360 lineage). Site https://ifm.ai/ | V (HF org page) |
| Licence | Apache-2.0 | V |
| Params / arch | "7B-class dense" decoder-only, trained from scratch. **I:** the BF16 GGUF is 18,010,413,440 B, which implies about 9.0B parameters, so "7B-class" understates it | V (card, API size); I (param count) |
| Context | 524,288 native | V |
| Tool calling | Own format with special tokens (`<ifm|tool_calls>`), variants `json`/`xml`/`xml_typed`; needs `--tool-call-parser k2_horizon` (vLLM has it) | V (card, vLLM docs) |
| llama.cpp parsing | Architecture support "merged in release b11454" (GGUF card). **A fix for tool calls being lost inside reasoning blocks landed only in llama.cpp b12830, a pre-release about 7 days old.** LM Studio engine 2.86.0 very likely predates it (I) | V (GGUF card; newreleases.io b12830); I |
| Thinking | `reasoning_effort` high/medium/low; card says high is required for best results and **at least 32,768 output tokens** to avoid truncation | V |
| Vision | None stated | V (absent) |
| GGUF | Official `IFM/K2-Horizon-7B-GGUF` / `K2-Horizon-7B-Q4_K_M.gguf`, 5,592,217,984 B, sha256 `eb89c15a0ae9712be2ee462bf43802de14200f20f93b73da6eb68c2ebdd28e4e`. The card says "GGUF agent task evaluations are pending" | V |
| Catalogs | Ollama: `ifm/k2-horizon` under a namespace, not a library entry (`ollama run hf.co/IFM/K2-Horizon-7B-GGUF:Q4_K_M` per card). LM Studio: manual import | V |
| Claimed benchmarks | SWE-bench Verified 72.4; Terminal-Bench 2.1 44.6 | C (very high for this size; unverified) |
| Fit | **Not suitable here.** About 9B dense (about 30 min cold prefill, I). It needs long high-effort reasoning (≥32k output tokens on a CPU decoding single-digit to low-teens tok/s means hours per hard turn, I). Its tool parsing in llama.cpp is days old | I |

## Additional candidates (at most three)

### 4. ibm-granite/granite-4.2-8b

| Item | Finding | Label |
|---|---|---|
| Repo / licence | https://huggingface.co/ibm-granite/granite-4.2-8b (official IBM org), Apache-2.0, released 2026-08-25 | V |
| Arch / context | **Plain dense transformer** (GQA 32/8 heads, RoPE), 8B; 128K native (512K extension). Standard KV cache, so prefix reuse is reliable | V (card); I (cache) |
| Tool calling | Qwen3-Coder XML `<tool_call><function=…><parameter=…>`; vLLM `qwen3_coder` parser; card names OpenCode among supported harnesses | V (card) |
| Thinking | Full (default) / `enable_thinking=False` / `low_effort=True` | V |
| GGUF | Official `ibm-granite/granite-4.2-8b-GGUF` / `granite-4.2-8b-Q4_K_M.gguf`, **5,347,917,952 B**, sha256 `16a9369d0805f80b7377d25d87f937a90c05dc04ad79173a52001e42c9aab311`, with a detached `.sig` signature per file | V (HF API tree) |
| Catalogs | Ollama library `granite4.2:8b` (5.3 GB, tools + thinking). LM Studio `lmstudio.ai/models/granite-4.2` returned 404 (catalog name not found under that slug) | V |
| Claimed benchmarks | SWE-bench Verified 47.67; SWE Pro 19.11; BFCL v4 52.39; LiveCodeBench v6 73.24; Terminal-Bench 2.1 20.56 | C |
| Independent evidence | Simon Couch (2026-09-02), helperbench refactoring task, Q4_K_M: Granite 4.2 8B scored 8/10 ("matches GPT 4.1"). The ~8B models "felt noticeably slower; chewing through the prompt and tool descriptions" | 3P |

### 5. LiquidAI/LFM2.5-8B-A1B (speed outlier, not recommended)

8.3B total / **1.5B active** hybrid MoE (18 gated-conv + 6 GQA layers), 128K context. Tool calls are Pythonic
between `<|tool_call_start|>`/`<|tool_call_end|>` (JSON via system prompt). **Licence `lfm1.0`, not OSI**
(V, https://huggingface.co/LiquidAI/LFM2.5-8B-A1B). It would have the fastest prefill (about 5 min cold, I), but
it combines a hybrid cache, a non-standard tool format and no coding/SWE claims (C: BFCL v4 49.73). The smaller
LFM 2.5 2.6B scored 0/10 in the same third-party agentic test (3P). Official GGUF repo
`LiquidAI/LFM2.5-8B-A1B-GGUF` exists (file sizes not checked).

Also considered and excluded: Gemma 4 E4B (4.5B effective / 8B with embeddings; claimed tau2 42.2, weaker than
Qwen3.5-4B on agentic claims, V card). Qwen3.6-35B-A3B and Qwen3-Coder-30B-A3B-class MoEs are far above 7 GB at
Q4. No small (<10B) Qwen3.6 model was found (3P search).

## Recommendation

**Primary: Qwen3.5-4B, Q4_K_M, served by LM Studio.**

- Repo `lmstudio-community/Qwen3.5-4B-GGUF`, file `Qwen3.5-4B-Q4_K_M.gguf`, 2,707,513,696 bytes (2.71 GB),
  sha256 `25082a7dd3776cc3c741c6347d3bd04523f05796607b3fbc32fa3a25dfa1418c` (HF LFS oid). Download it through LM
  Studio's catalog (Qwen3.5 → 4B) so the catalog-curated template and parser apply. Skip the mmproj unless
  images are needed.
- Why: under the measured CPU it is the only credible tool-calling coding model with about 4B active parameters,
  so it has the lowest cold-prefill cost (about 13 min or less for 21k tokens, I). The licence is Apache-2.0, it
  comes from the official publisher with a catalog listing, and its tool format (Qwen3-Coder XML) is the one
  llama.cpp parses natively. Its agentic claims (TAU2 79.9, BFCL-V4 50.3, C) are on par with Granite 8B at half
  the size.
- Why LM Studio over Ollama: Ollama issue #14493 reports Qwen3.5 tool calls mis-parsed (Hermes vs XML, tool calls
  inside `<think>`) and is still open. Ollama's default context is small and must be raised server-side, because
  the OpenAI-compatible endpoint cannot set `num_ctx` per request (I). LM Studio sets context length at model load
  and is already the runtime discovered by the W5 host probe.
- Settings to try first (I): context length 32768; `enable_thinking=false` for the first qualification run, to
  save decode time on CPU; keep Kilo's system prompt and tool list byte-stable so the prefix cache applies.
- **Go/no-go check on first run:** look for "forcing full prompt re-processing" in the LM Studio server log on
  turn 2. If every turn re-prefills about 21k tokens, the hybrid architecture makes the model unusable on this
  build. Switch to the fallback rather than tuning.

**Fallback: Granite 4.2 8B, Q4_K_M** (needs a second download authorization).
`ibm-granite/granite-4.2-8b-GGUF` / `granite-4.2-8b-Q4_K_M.gguf`, 5,347,917,952 bytes, sha256
`16a9369d0805f80b7377d25d87f937a90c05dc04ad79173a52001e42c9aab311` (IBM-signed `.sig` alongside). It is a plain
dense transformer, so prefix-cache reuse is reliable. It has the best independent agentic evidence (3P 8/10) and
uses the same XML tool format. The cost is about 2x the cold prefill (about 26 min, I). Runtime: LM Studio
(manual HF import, since there is no catalog page), or Ollama `granite4.2:8b`, a library entry with a tools badge.

**Not recommended:** MiMo-V2.6-Distill-Qwen-9B. It has the best claimed SWE numbers, but it is the slowest
(9B hybrid) and carries both the prefill and the cache risk; revisit it only if Qwen3.5-4B passes the cache check
and the quality gap is the blocker. K2-Horizon-7B is effectively 9B, needs reasoning budgets of 32k or more
tokens, and its llama.cpp tool parsing was fixed only in a pre-release.

## Open items (not verified in this pass)

1. llama.cpp build inside LM Studio engine 2.86.0 (does it include the #22384 hybrid checkpoint fix and a
   Qwen3-Coder XML parser?).
2. Real prefill tok/s for Qwen3.5-4B (DeltaNet CPU kernels) versus the measured qwen3 4B figure.
3. Whether Kilo 7.8.40's first prompt stays byte-identical across turns (needed for any cache reuse).
4. LM Studio catalog entries for Granite 4.2, MiMo and K2-Horizon under other slugs.
