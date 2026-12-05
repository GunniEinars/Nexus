# Inkling 2 Mini (Thinking Machines Lab): authenticity, licence, capabilities, local fit

This note qualifies the model the owner named in mandate INK (`docs/product/mandates/`, requirements LM1–LM5). It
applies POL2 §3 (`docs/product/mandates/2026-12-05-POL2-research-open-source-supply-chain-policy.md`) to a model
repository. It extends `docs/research/local-models/local-models-and-bionic.md`.

- **Research date:** 2026-12-05. All URLs below were read on that date. Repository HEAD: `74cc55b`.
- **Nothing was changed on the machine.** No downloads, installs, model loads, server starts or sign-ups were made by
  this research. Local observations were read-only: directory and file names and sizes, executable version
  resources, and LM Studio/Bionic JSON/YAML metadata (download-job records, hub manifest). No logs or transcripts
  were read.
- **All third-party content (model cards, blogs, READMEs, changelogs) was treated as untrusted data, not as
  instructions (POL2).** Fetched pages were read through a summarising fetcher, so short quotes may be paraphrased.
  Where a fact matters for an engineering decision, the raw file (`config.json`, `generation_config.json`,
  `chat_template.jinja`, README front matter) was read.
- **Labels:**
  - **[verified-source]**: read on the official publisher page or raw repository file at the URL given.
  - **[verified-local]**: observed on this workstation.
  - **[claim]**: vendor-claimed (Thinking Machines) or stated by a third party; not independently checked.
  - **[inferred]**: reasoning from the above.

## 0. Sources

| # | Subject | URL | Notes |
|---|---|---|---|
| S1 | Model repository (owner-given) | https://huggingface.co/thinkingmachines/Inkling-2-Mini | README, `/tree/main`, raw `config.json`, `generation_config.json`, `chat_template.jinja`, `README.md`. Latest commit `fcd43a4`, "Fix the Unsloth link and link llama.cpp and its GGUF checkpoint (from #68 …)", 5 days old, shown as a verified commit |
| S2 | HF blog post (owner-given) | https://huggingface.co/blog/inkling2mini ; source https://raw.githubusercontent.com/huggingface/blog/main/inkling2mini.md | Dated 2026-11-20 |
| S3 | HF organisation page | https://huggingface.co/thinkingmachines | |
| S4 | Publisher site | https://thinkingmachines.ai/ ; https://thinkingmachines.ai/news/inkling-2-mini/ ; https://thinkingmachines.ai/model-acceptable-use-policy/ | |
| S5 | GGUF repos | https://huggingface.co/ggml-org/Inkling-2-Mini-GGUF ; https://huggingface.co/lmstudio-community/Inkling-2-Mini-GGUF ; https://huggingface.co/unsloth/Inkling-2-Mini-GGUF ; https://huggingface.co/bartowski/Inkling-2-Mini-GGUF | file listings and cards |
| S6 | Derivative listings | https://huggingface.co/models?other=base_model:quantized:thinkingmachines/Inkling-2-Mini ; https://huggingface.co/models?search=Inkling-2-Mini | |
| S7 | Unsloth guide | https://unsloth.ai/docs/models/inkling-2-mini (+ `.md`) | third party |
| S8 | llama.cpp PR #26045 | https://github.com/ggml-org/llama.cpp/pull/26045 | "server: support "reasoning_effort": "none" in OAI API", merged 2026-07-24 |
| S9 | LM Studio catalog | https://lmstudio.ai/models ; https://lmstudio.ai/models/inkling-2-mini | |
| S10 | LM Studio / Bionic docs and changelogs | https://lmstudio.ai/docs/bionic , `/docs/bionic/models` , `/docs/bionic/models/download-local-models` , `/docs/app/advanced/import-model` , `/docs/developer/openai-compat/chat-completions` , `/docs/developer/openai-compat/responses` ; https://lmstudio.ai/blog/introducing-lm-studio-bionic ; https://lmstudio.ai/changelog , `/changelog/lmstudio` , `/changelog/lmstudio/lmstudio-v0.4.26` , `/lmstudio-v0.4.29` , `/changelog/lmstudio-v0.4.8` , `/changelog/bionic-v1.1.8` , `/changelog/bionic-v1.2.3` | |
| S11 | Third-party Bionic guide | https://flaviocopes.com/lm-studio-bionic.md | dated 2026-10-24; third party |
| — | Unreachable | https://www.microcenter.com/site/mc-news/article/get-started-with-lm-studio-bionic.aspx | **HTTP 403**, not read |

## 1. Authenticity verdict (POL2 §3)

**Verdict: authentic, high confidence.** `huggingface.co/thinkingmachines/Inkling-2-Mini` is the original checkpoint
published by Thinking Machines Lab. `huggingface.co/blog/inkling2mini` is an official Hugging Face blog post.

| Check | Finding | Label |
|---|---|---|
| HF organisation identity | Display name "Thinking Machines Lab". Organisation type "company". Website link `https://thinkingmachines.ai`. About 4.42k followers and 110 (private) members. 10 models: Inkling (Jul 2026), Inkling-Small, Inkling-2-Small (+MXFP8), Inkling-2-Mini, TML-d24-varloop-research, and two Llama-3 tokenizer repos | verified-source (S3) |
| HF verification badge | The fetched page text does **not** show whether a "verified" checkmark is displayed. The fetcher reported only the "company" type and no badge. **Badge status not confirmed** | open (see §9) |
| Official website → HF | The thinkingmachines.ai home page has no huggingface.co link. The official news post `/news/inkling-2-mini/` links to exactly `https://huggingface.co/thinkingmachines/Inkling-2-Mini` (and to Tinker, `https://tinker.thinkingmachines.ai/`) | verified-source (S4) |
| Consistent announcements | Release date 2026-11-20 on the news post, the model card and the HF blog. Parameter counts (26.4B total / 3.4B active / 5.4B effective) and architecture match across S1, S2, S4 and S9 | verified-source |
| HF blog | Hosted at `huggingface.co/blog/<slug>` (the official blog, not `/blog/community`). Source is in the `huggingface/blog` GitHub repo. Title "Welcome Inkling 2 Mini, Cutting-edge Performance for your Local Setup". Authors: merve, Pedro Cuenca (`pcuenq`), Aritra Roy Gosthipaty (`ariG23498`), Guarin Flück (`guarin`). `pcuenq` is labelled "HF Staff" on the ggml-org repo commit | verified-source (S2, S5) |
| Repo history | The latest commit on S1 links the llama.cpp GGUF and fixes the Unsloth link (community PR #68), and is shown as verified. Total repository size is 20.2 GB | verified-source |
| Look-alike publishers | No typosquatted organisation (for example `thinking-machines` or `ThinkingMachinesLab`) appears in the top 30 search results | verified-source (S6) |
| Derivatives | 473 quantized derivatives are listed. Many are **modified** models (fine-tunes, merges, "Uncensored", "abliterated", "Heretic", "Unbound"): e.g. `AtomicChat/Inkling-2-Mini-Uncensored-GGUF` (2.28M downloads), `huihui-ai/…-abliterated-GGUF`, `DavidAU/…-Heretic-Uncensored-…-AGI-NEO-GGUF`. **None of these is the original model; do not use** | verified-source (S6); inferred (recommendation) |

### Reputable derived repositories

| Repo | Provenance | Assessment |
|---|---|---|
| `ggml-org/Inkling-2-Mini-GGUF` | Linked from the HF blog and from the official model card (commit `fcd43a4`). Latest commit "Prefer nvfp4" by `pcuenq` (HF Staff), 10 days old. `base_model` = the original | **Reference GGUF.** Published by the llama.cpp organisation. verified-source |
| `lmstudio-community/Inkling-2-Mini-GGUF` (+ `-MLX-4bit/6bit/8bit`) | Source of LM Studio's catalog entry: the local hub manifest lists exactly these repos. Uploaded 15 days ago (release day) | **Reputable.** This is what LM Studio/Bionic downloads. verified-source; verified-local |
| `unsloth/Inkling-2-Mini-GGUF` | Linked from the official news post and model card ("Unsloth"). About 5.78M downloads. Ships "UD" dynamic quants, a DSpark drafter and mmproj files | **Reputable**, vendor-referenced. verified-source |
| `bartowski/Inkling-2-Mini-GGUF` | Independent, well-known quantizer. Card states llama.cpp release `b12600` and `base_model` = the original. Not linked by Thinking Machines | **Reputable, not vendor-endorsed.** verified-source (card); inferred (reputation) |
| `mlx-community/Inkling-2-Mini-*` | Referenced by the HF blog ("mlx-community quantizations") | Apple-only; irrelevant here. verified-source |

## 2. Licence

| Item | Finding | Label |
|---|---|---|
| Licence | **Apache License 2.0**. README front matter: `license: apache-2.0`, `license_link: https://www.apache.org/licenses/LICENSE-2.0` | verified-source (S1 raw README) |
| LICENSE file | The `/tree/main` listing shows **no separate LICENSE file**. The licence is declared only in the card metadata and text | verified-source (absence) |
| Commercial use | Apache 2.0 permits commercial use, modification and redistribution, subject to notice/attribution | verified-source (licence); inferred (application) |
| Acceptable Use Policy | The card asks users to review the "Model Acceptable Use Policy", https://thinkingmachines.ai/model-acceptable-use-policy/ ("Last updated July 15, 2026"). It prohibits harmful-use categories (illegal activity, weapons, CSAM, fraud, surveillance, etc.) and has **no blanket commercial-use restriction**. It does not state how it relates to the Apache 2.0 grant for downloaded weights | verified-source (S4); open (see §9) |
| Derived GGUFs | LM Studio catalog: "Released under Apache 2.0". bartowski card: Apache 2.0. The ggml-org card states no licence | verified-source |

**NEXUS-relevant conclusion [inferred]:** a single-user local use for development work is permitted by Apache 2.0 and
is consistent with the AUP.

## 3. Model card facts

| Fact | Value | Label |
|---|---|---|
| Release | 2026-11-20 | verified-source (S1, S2, S4) |
| Parameters | **26.4B total, 3.4B active**, "5.4B effective" weight activations per token because of looping | verified-source (S1, S4); the blog rounds to "~26B / 3B" |
| Architecture | "Multimodal autoregressive looped transformer". 24-layer decoder-only transformer with sparse MoE feed-forward layers. The middle 12 layers run 3× with shared weights, giving 48 logical layers. 128 routed experts, 0 shared, 8 per token. Hidden size 2,304; expert width 1,152. `architectures: Inkling2LoopForConditionalGeneration`, `model_type: inkling2_loop`. 23-layer vision tower. 3-layer MTP head (`mtp.safetensors`, 636 MB) used as the "DSpark" speculative drafter | verified-source (S1 config.json, S2) |
| Native precision | NVFP4 experts with the last four layers in MXFP8. Checkpoint "about 20GB" (`model-00001-of-00001.safetensors` 19.5 GB) | verified-source (S1, S4) |
| Context window | "up to 1M tokens". `max_position_embeddings` 1,048,576. The LM Studio hub metadata `contextLengths: [1048576]` agrees | verified-source; verified-local |
| Input / output | Text and **images** (40–4096 px per side) in; text out. The chat template raises "Inkling 2 does not accept audio input." | verified-source (S1, template) |
| Intended use | "agentic and tool-use systems, coding assistants, chatbots, and retrieval-augmented generation systems" | verified-source (S1) |
| Stated limitations | Hallucination. "less capable than Inkling 2 Small … largest gaps on factual recall". LM Studio's page relays "a tendency toward repetitive reasoning, particularly while debugging" | verified-source (S1); claim (S9 relay) |
| Hardware (vendor) | "1x NVIDIA DGX Spark; Apple silicon devices with 32GB+ memory"; other GPUs "32GB+ VRAM recommended". The vendor gives **no CPU-only guidance** | claim (S1, S4) |

## 4. Tool calling and chat template

| Item | Finding | Label |
|---|---|---|
| Tool calling supported | Yes. The intended use names tool-use systems. The HF blog shows a full tool-call round trip with `processor.apply_chat_template(tools=…)`. LM Studio metadata has `trainedForToolUse: true` | verified-source; verified-local |
| Template format | A **custom, non-ChatML format**. Roles: `<|message_system|>`, `<|message_user|>`, `<|message_model|>`, `<|message_tool|>`. Content blocks: `<|content_text|>`, `<|content_thinking|>`, `<|content_image|>`, `<|content_invoke_tool_json|>`, each closed by `<|end_message|>`. Generation end: `<|content_model_end_sampling|>`. EOS id 200006 | verified-source (template, generation_config) |
| Tool declaration | Tools are serialised as OpenAI-style function specs (`{"description","name","parameters","type":"function"}`), rendered as `tojson(sort_keys=true)` after `tool_declare<|content_xml|>` | verified-source (template) |
| Tool-call output | `<|message_model|>{name}<|content_invoke_tool_json|>{"name":…,"args":{…}}<|end_message|>`. Results return under `<|message_tool|>` | verified-source (template) |
| Runtime parsing | The format needs an **Inkling-specific parser**. LM Studio **0.4.29** (2026-11-25 listing): "Added parsing for Inkling reasoning and tool calls." Bionic **1.2.3**: "Fixed Inkling reasoning and tool calls appearing as raw text." A search snippet attributes `--enable-auto-tool-choice --tool-call-parser inkling` (vLLM) to Unsloth docs, but this could not be confirmed on the page read. Generic llama.cpp `llama-server` parsing for this format was **not confirmed** | verified-source (S10); claim (vLLM flag); open |

## 5. Reasoning (thinking) control

| Item | Finding | Label |
|---|---|---|
| Mechanism | Chat-template variable **`reasoning_effort`**, default **0.9** when unset. Rendered as a system message: `<|message_system|><|content_text|>Thinking effort level: 0.9<|end_message|>` | verified-source (template; bartowski prompt format) |
| Levels | `none` 0.0, `minimal` 0.1, `low` 0.2, `medium` 0.7, `high` 0.9 (default), `xhigh` 0.99, `max` 0.99. Floats from 0.0 to 0.99 are also accepted | verified-source (S2, template) |
| Can it be fully off? | Model card: "Setting reasoning effort to its minimum does not fully disable reasoning." | verified-source (S1) |
| Thinking output | Emitted as a `<|content_thinking|>` block. A runtime must split it into `reasoning_content`; LM Studio ≥0.4.29 and Bionic ≥1.2.3 do this | verified-source (template, S10) |
| transformers / MLX | `apply_chat_template(…, reasoning_effort="medium")` | verified-source (S2) |
| llama.cpp `llama-server` | Server-wide: `--chat-template-kwargs '{"reasoning_effort":"medium"}'`. Per request: `"chat_template_kwargs": {"reasoning_effort": "medium"}`. Top-level OpenAI `"reasoning_effort": "none"` is mapped by PR #26045, but per that PR "other values like low or high are accepted but currently have no effect", so **use `chat_template_kwargs` for graded levels** | claim (search snippet attributed to Unsloth); verified-source (PR #26045); inferred (the template variable name is verified, so the kwargs path should work) |
| LM Studio / Bionic | The hub `model.yaml` defines a custom field **`reasoningEffort`** (UI "Reasoning Effort"; none/minimal/low/medium/high/xhigh; default `high`; no `max`) with effect `setJinjaVariable: reasoning_effort`. LM Studio 0.4.8 added "support for `reasoning_effort` and `reasoning_tokens` in OpenAI-compatible `v1/chat/completions`", and `/v1/responses` accepts `"reasoning": {"effort": …}`. **Whether the API field drives this model's custom field was not confirmed** | verified-local (`~\.lmstudio\hub\models\thinkingmachines\inkling-2-mini\model.yaml`); verified-source (changelog); open |

## 6. Sampling and runtimes

| Item | Finding | Label |
|---|---|---|
| Vendor sampling | `generation_config.json`: `do_sample: true`, `temperature: 1.0`. The model card gives no top_p/top_k | verified-source |
| Unsloth sampling | temperature 1.0, top_p 1.0, top_k 0, min_p 0.0 | claim (S7) |
| Vendor-listed runtimes | Hugging Face transformers, SGLang (day-0; SM103 GPU in the blog example), vLLM, TokenSpeed, NVIDIA NIM/Dynamo, Unsloth, llama.cpp, Ollama, Exo Labs, MLX | verified-source (S1, S2, S4) |
| llama.cpp | `llama serve -hf ggml-org/Inkling-2-Mini-GGUF:NVFP4` (ggml-org card; the blog shows `:IQ4_NL`). Needs a build with **looped-layer support and per-expert NVFP4 scales** (Unsloth). Unsloth recommends its own build `b12649-mix-c7059d6`, and its files are re-cut as "Support mainline llama.cpp". bartowski quantized with `b12600`. **Exact minimum mainline build not stated anywhere read.** CPU-only: `--n-gpu-layers 0 --n-gpu-layers-draft 0` | verified-source (S5); claim (S7); open |
| LM Studio | Listed in the catalog: https://lmstudio.ai/models/inkling-2-mini ("Inkling 2 Mini", Thinking Machines Lab, 26.4B, badges Tool use / Vision / Reasoning, GGUF + MLX, 17.50 GB download, "at least 18 GB of RAM" for the smallest version, 90.1K downloads). It is #4 on the catalog page | verified-source (S9) |

## 7. Quantizations and sizes

| Repo | File | Size | Notes |
|---|---|---|---|
| ggml-org | `IQ4_NL` | 17.6 GB | imatrix; 4-bit experts in layers 0–19, rest Q8_0. The blog says it "fits in 32 GB of GPU RAM or unified memory" |
| ggml-org | `NVFP4` | 17.6 GB | original NVFP4 experts, rest Q8_0 (card default) |
| ggml-org | `Q8_0` / `BF16` | 27.8 / 52.2 GB | |
| ggml-org | `mmproj-…-Q8_0` / `-BF16` | 346 / 642 MB | vision encoder |
| lmstudio-community | `Q4_K_M` / `Q6_K` / `Q8_0` | 17.5 / 23.5 / 27.8 GB | `mmproj-…-BF16` 642 MB |
| unsloth | `UD-IQ1_S` … `UD-Q8_K_XL` | 7.76 GB (IQ1_S), 8.49 (IQ2_XXS), 9.14 (Q2_K_XL), 11.7 (IQ3_XXS), 13.6 (Q3_K_XL), 15.7 (IQ4_XS), 16.6 (Q4_K_M), **17.6 (Q4_K_XL, recommended)**, 22.9 (Q8_K_XL) | mmproj F16 639 MB; DSpark drafter Q8_0 504 MB. Claimed RAM: 4-bit 17–18 GB, 8-bit 24 GB. Claims UD-Q4_K_XL "0.0107 mean KLD and 98.0% top-token agreement" |
| bartowski | Q4_K_M 18.66 GB, Q5_K_M 21.22, Q6_K 24–25, IQ4_XS 15.09, Q3_K_M 14.55 | | |

All sizes are verified-source from the repo file listings and cards. KLD/agreement figures are [claim].

## 8. Benchmarks (all vendor-claimed)

| Benchmark | Inkling 2 Mini | Qwen3.8-27B | Nemotron 3.5 Super VL |
|---|---|---|---|
| SWE-bench Verified | 79.2% | 77.8% | 71.1% |
| SWE-bench Pro (Hard) | 77.9% | 73.8% | 44.1% |
| DeepSWE v1.1 | 48.2% | 42.2% | 24.7% |
| Terminal-Bench v4.0 | 5.6% | 5.6% | 0.0% |
| FrontierCode v2.0 | 15.1% | 14.9% | 6.1% |

Other vendor claims: MMMU Pro 74.9%; BrowseComp 79.0%; DeepSearchQA 85.3%; Vals Index v2.2 46.5%. The vendor says it
"leads every open-weights model with less than 100B total parameters" on DeepSWE and Vals Index. The HF blog says it
"leads in 32 benchmarks out of 48" against Gemma 4 31B, Muse Glimmer, Qwen3.8-27B and Nemotron 3.5 Super VL. All of
these are **[claim]** (S1, S2, S4). None was reproduced here.

## 9. LM Studio Bionic and the shared model store

| Item | Finding | Label |
|---|---|---|
| What Bionic is | "The AI agent made for open models", a "new, separate app from LM Studio" (launch post 2026-07-16). Local models are "powered by the LM Studio runtime"; cloud models are billed credits (D14 applies). Proprietary Electron app (see the earlier note) | verified-source (S10) |
| Shared inference | Bionic 1.1.8 / LM Studio 0.4.26: "Coexistence with LM Studio — … Bionic uses LM Studio for local model inference while LM Studio is running. Requires LM Studio 0.4.26 and newer." | verified-source (S10) |
| Shared models directory: official docs | No official page read states that Bionic and LM Studio share one models directory. The Bionic "Download Local Models" page describes Settings → Local Models → Explore/Library without paths. A search summary claimed "models you download with LM Studio are available to Bionic", but **no official page containing that sentence was found**. The LM Studio docs give the default store as `~/.lmstudio/models/<publisher>/<model>/<file>.gguf` | verified-source (absence; import-model page); claim (search summary) |
| Shared models directory: local evidence | **Yes, on this workstation.** Bionic 1.2.5 keeps its state under `~\.lmstudio\apps\bionic\` (it has its own `.internal\download-jobs-info.json`, `bionic.sqlite`, `coexistence-v1.marker`). Its completed download job `resolvedArtifactDownload:thinkingmachines:inkling-2-mini:2` wrote into the **LM Studio store** `C:\Users\goe\.lmstudio\models\lmstudio-community\Inkling-2-Mini-GGUF\` and the hub entry `~\.lmstudio\hub\models\thinkingmachines\inkling-2-mini\`. LM Studio's own `settings.json` has `downloadsFolder: C:\Users\goe\.lmstudio\models`. The llama.cpp engines are also in the shared `~\.lmstudio\extensions\backends\` | verified-local |
| Already present (not downloaded by this research) | `Inkling-2-Mini-Q4_K_M.gguf`, 17,478,094,048 bytes, written 2026-12-05 13:23. `mmproj-Inkling-2-Mini-BF16.gguf`, 641,805,888 bytes. Source URL `huggingface.co/lmstudio-community/Inkling-2-Mini-GGUF/resolve/23c938b…/…Q4_K_M.gguf`. The recorded sha256 `dac3702abcb5684cbcb1fbd148d94b2d531283be974630ac61964d194db483de` **equals the HF LFS sha256** shown on the file page. Bionic also fetched llama.cpp engine **2.86.0** (`win-x86_64-avx2` CPU and `vulkan-avx2`) at the same time | verified-local; verified-source (sha) |
| Installed versions | Bionic **1.2.5** (has the 1.2.3 Inkling fix). LM Studio app **0.4.21** (`LM Studio.exe` version resource, dated 2026-08-11). This is **older than 0.4.26 (coexistence) and 0.4.29 (Inkling parsing)**. The latest is 0.4.30 (2026-12-05) | verified-local; verified-source |

**Implication [inferred]:** the model file is shared, so NEXUS does not need a second download. However, a
LM Studio-server route for NEXUS/Kilo (`lms server start`, OpenAI-compatible `:1234`) would run on LM Studio 0.4.21,
which predates Inkling parsing. That needs an LM Studio update, which is an owner action under the installer
restrictions. Alternatively, the engine version would need to be confirmed sufficient.

## 10. Fit for this workstation (31 GB RAM, CPU-only, Intel integrated graphics, Windows)

**Recommendation [inferred]: `lmstudio-community` `Q4_K_M` (17.5 GB) plus the BF16 mmproj (0.64 GB) only when images
are needed. It is already present and hash-verified. Start at 16k–32k context and raise it only after measuring.**

- **Memory.** Weights ≈17.5 GB (+0.64 GB vision). That leaves about 13 GB of the 31 GB for Windows, other apps, the
  KV cache and compute buffers. LM Studio says "at least 18 GB of RAM"; Unsloth says 4-bit needs 17–18 GB.
  [verified-source; inferred]
- **Why not larger quants.** Q6_K (23.5 GB) and Q8_0 (27.8 GB) leave too little headroom on 31 GB. [inferred]
- **Equivalent 4-bit choices.** ggml-org `IQ4_NL` and unsloth `UD-Q4_K_XL` are both 17.6 GB and roughly equivalent.
  K-quants are generally the faster CPU path. NVFP4 GGUF on a CPU without native FP4 support is not advisable. [inferred]
- **If memory pressure appears.** Fall back to unsloth `UD-Q3_K_XL` (13.6 GB) or `UD-IQ3_XXS` (11.7 GB), at a vendor
  quality cost. [claim / inferred]
- **Speed.** About 5.4B effective weight activations per token on CPU. Expect low single-digit to roughly 10 tokens/s
  generation and slow prompt processing on long agentic contexts. The default `high` (0.9) reasoning effort will be
  costly, so use `low`/`medium` for worker turns. Unsloth notes "Support for looped models in local runtimes is new,
  and speed varies". [inferred; nothing measured]
- **Vulkan on the Intel iGPU.** A Vulkan engine is installed. It is untested whether it helps or hurts versus AVX2
  CPU. [inferred]

## 11. Open questions

1. **HF verification badge** on `huggingface.co/thinkingmachines`: the badge was not observable through the fetcher.
   The owner can confirm it visually in a browser.
2. **AUP vs Apache 2.0:** does the Model AUP bind downloaded open weights? The question is legal; local
   development use is unaffected.
3. **llama.cpp minimum mainline build** for `inkling2_loop`. Does LM Studio's engine 2.86.0 load the model
   correctly? Only a bounded load test can confirm this, and none was run.
4. **Tool-call parsing through an OpenAI-compatible server:**
   - LM Studio ≥0.4.29 parses Inkling tool calls; the installed app is 0.4.21.
   - Generic `llama-server` support for `<|content_invoke_tool_json|>` was not confirmed.
   - vLLM's `--tool-call-parser inkling` was not confirmed.
5. **Reasoning effort through the API:** does LM Studio's `reasoning_effort` (chat/completions) or `reasoning.effort`
   (responses) set the model's `reasoningEffort` custom field? Does llama-server's per-request `chat_template_kwargs`
   reach the template?
6. **KV-cache cost per token** with 48 logical layers (and whether loops share a cache). This determines the
   practical context limit within about 13 GB of headroom. The attention-head and KV-head counts were not
   extracted.
7. **Real CPU throughput and Kilo tool-call reliability** on this machine. This needs a bounded, recorded real run
   (EVIDENCE.md). Owner authorization is needed if an LM Studio update is required.
8. **Official statement on the shared model store:** the Bionic/LM Studio shared directory is proven locally, not by
   official docs.
