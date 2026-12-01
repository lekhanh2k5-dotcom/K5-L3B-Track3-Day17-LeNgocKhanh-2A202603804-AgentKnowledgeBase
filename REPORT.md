# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Lê Ngọc Khánh · **MSSV:** 2A202603804 · **Provider / model:** `LLM_PROVIDER=openai` (OpenRouter), `MODEL_STRONG=MODEL_FAST=deepseek/deepseek-v4.1-flash-1017` (0.02 / 0.20 USD per 1M token in / out)

## 0. Đọc repo

1. **Công bằng:** mọi hệ thống trả lời qua cùng `generate()` + `ANSWER_SYSTEM`, cùng model và `max_tokens`; chỉ **ngữ cảnh** khác nhau, nên chênh lệch accuracy đến từ retrieval chứ không từ prompt. Cache giữ kết quả ổn định và phát lại latency gốc. `run_one` gọi `reset_usage()` trước/sau mỗi câu nên chi phí đo riêng từng hệ thống; judge chạy sau khi usage đã chốt nên không bị tính. Token của thread song song nằm trong bộ đếm thread-local `usage()`, được cộng vào thread gọi (`_merge`) dưới khóa `_lock` khi job trong `imap` xong.
2. **Metadata:** `url, title, section, prev, next, links, symbols` + `markdown`. `links`/`next` → `follow_links` (Part 3) và cạnh `LINKS_TO`/`NEXT` (Part 5); `section` → node `section:` + `IN_SECTION`; `symbols` (`api.html#Chart_load` → `Chart.load`) → node `sym:` + `MENTIONS`, và `MEMBER_OF` → `obj:Chart`.
3. **Loại câu hỏi:** single_hop 13 · multi_hop 4 · cross_component 3 · aggregation 2 · unanswerable 2 · conflict 1. Dự đoán flat thua ở **multi_hop, cross_component, conflict** (lời giải rải 2–3 trang, top-6 có thể chỉ chứa một phía, không có cơ chế so nguồn) và có thể cả **aggregation** (danh sách bị cắt qua nhiều chunk).

## 1. Khám phá corpus

| Section | Trang | Section | Trang | Section | Trang |
|---|---|---|---|---|---|
| timeline-js | 24 | features | 12 | integrations | 6 |
| timeline-react | 21 | installing | 10 | about | 5 |
| examples | 13 | basics | 8 | graph-nexus / site | 3 / 1 |
| best-practices | 7 | **Tổng** | **110** | | |

Dài nhất / ngắn nhất: `graph-nexus-timeline-js-api` (41 246 ký tự) / `examples-teammessages` (105) · **16** cặp gần trùng (Jaccard shingle-5 ≥ 0.5), toàn bộ `timeline-react-*` ↔ `timeline-js-*` · Top symbol: `Chart.load` (12 trang), `Chart.layout` (10), `Chart.foreground` (8) · chỉ 34/110 trang có `symbols`.

**Nhận xét:** truy vấn về timeline kéo cả hai bản sao vào top-k, chiếm chỗ và giảm độ đa dạng bằng chứng. Dữ kiện PDF export nằm ở 3 trang và còn mâu thuẫn nhau (q11), nên không chunk đơn lẻ nào đủ. Độ dài lệch ~400 lần: trang API dài sinh nhiều chunk lấn át trang ngắn, còn trang rất ngắn có ít từ để BM25 khớp. Tín hiệu API "miễn phí" (`symbols`) khá thưa.

## 2. Chunking, BM25, flat RAG

Đo trên cả 23 câu có gold, top-6:

| Chỉ số | `fixed` (499 chunk) | `heading` (808 chunk) |
|---|---|---|
| Có ≥ 1 gold trong top-6 | 23/23 | 23/23 |
| Gold ở top-1 | 17/23 | **21/23** |
| Rank TB của gold đầu tiên | 1.30 | **1.17** |
| Recall đủ mọi gold | 92.0% | **93.5%** |

Ví dụ: q11 heading gom đủ 3/3 gold (fixed 2/3); q09 heading đưa gold lên hạng 1 (fixed hạng 2); q18 ngược lại (heading hạng 4, fixed hạng 2).

**Breadcrumb** chèn tiêu đề trang + đường heading vào đầu chunk, nên chunk vẫn khớp từ khóa của câu hỏi dù phần thân không nhắc lại. Với "How do I check WebGL support?", top-1 của heading là đúng mục *"WebGL > How to check if your environment supports WebGL"*, còn fixed chỉ trả đoạn đầu trang. **Tokenizer** tách `camelCase` và dấu chấm nên `GraphNexus.webGLSupport()` sinh `web`, `gl`, `support`, khớp "WebGL support" dù tài liệu chỉ viết tên API. **q18 là ngoại lệ**, nhiều khả năng vì heading có nhiều chunk hơn nên chunk đúng phải cạnh tranh với nhiều chunk ngắn có "upgrade/deprecation" trong breadcrumb, còn cửa sổ 1200 ký tự của fixed gom được nhiều từ của câu hỏi hơn. (Ghi chú cài đặt: `heading_chunks` không cắt giữa code fence; 25 chunk > 2000 ký tự vì giữ trọn code block.)

## 3. Agentic loop

| Câu | Bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| q01 | 1 | answer | judge: sufficient |
| q07 (aggregation) | 3 | search → open_page(graph-nexus-features-graph-centrality) → answer | judge: sufficient |
| q24 (unanswerable) | 4 | search → **follow_links**(graph-nexus) → search → search | bước 4 thêm 0 bằng chứng (kẹt, cũng là bước cuối `max_steps=4`); `sufficient=False` → "The documentation does not cover this." |

20/25 câu dừng ngay bước 1; chỉ q24/q25 dùng `follow_links`. So với flat, agentic tốn **2,3× chi phí** (0,000148 vs 0,000064 USD/câu), **2,5×** lời gọi (2.5 vs 1.0) và token vào (2668 vs 1052), **2,3×** latency (5,91 vs 2,62 s). Đổi lại accuracy chỉ +2 điểm % (96% vs 94%), CI [+0,00; +0,06] chạm 0 nên chưa đủ để khẳng định tốt hơn. Lợi ích rõ ở q07 (`open_page` đọc trọn danh sách độ đo centrality) và tín hiệu `sufficient=False` ở câu unanswerable; chi phí tăng chủ yếu từ vài câu khó.

## 4. Compiled wiki

- **CONFLICT PDF** (`data/wiki/dependencies-security.md:95`): *"PDF export has no dependencies because the PDF writer is built into Nexus" [graph-nexus-features-pdf-export] vs "using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins" [graph-nexus-about-security]*, kèm [graph-nexus-integrations-third-party-libraries] cùng phía PDFKit.
- **Kiểm chứng:** cả hai câu có nguyên văn trên trang gốc (`features-pdf-export` dòng 20: *"None. The PDF writer is built into Nexus…"*; `about-security` dòng 27: *"Using PDF chart export requires importing PDFKit…"*). Đây là **mâu thuẫn thật trong tài liệu**, không phải model bịa; compiler nêu cả hai phía kèm slug, không tự chọn bên, đúng `COMPILE_SYSTEM`.
- **Dòng khác — báo động giả:** *frameworks*: `npm install file:./graph-nexus-1.0.0.tgz` vs `npm add file:…` — `npm add` là alias của `npm install`; compiler coi khác biệt câu chữ là mâu thuẫn. Hai kiểu giả khác: *thiếu thông tin chứ không trái ngược* (kích thước mặc định 100px chỉ có ở trang API; chính dòng lint ghi *"the fallback size is not mentioned"*) và *hòa giải được* ("không có dependency bắt buộc" vs "dependency thêm cho map mode/PDF" — `basics-architecture` nói rõ là tùy chọn). Dòng đầu `_lint.md` (*"…global conflicts"*) bị đếm nhầm vì `build()` khớp `"CONFLICT"` không phân biệt hoa thường → thực tế **21** chứ không phải 22. Ngược lại, cặp Leaflet (*"ships inside the package"* [site] vs *"must be loaded… before the map is shown"* [basics-map-mode]) cùng dạng với PDF, nhiều khả năng là mâu thuẫn thật.
- **Chi phí index wiki:** 132 lời gọi, 214 962 / 213 080 token, **$0.0469**.
- **Sự cố:** lần build đầu 67/110 trang có ghi chú rỗng nên không tìm ra mâu thuẫn PDF — DeepSeek V4.1 là model suy luận, tiêu hết `max_tokens` (800–2000) cho reasoning ẩn. Đã sửa bằng `THINKING_FLOOR` cho provider `openai` (`kb/llm.py`) + `LLM_MIN_MAX_TOKENS=6000` (còn 3 trang rỗng). Chi phí lời gọi hỏng (~$0.06) không tính ở trên.

## 5. Knowledge graph

| Lớp | Node | Cạnh |
|---|---|---|
| deterministic | Page 110 · Section 11 · Symbol 266 · Object 11 | MENTIONS 434 · LINKS_TO 347 · MEMBER_OF 256 · IN_SECTION 110 · NEXT 95 (= 1242) |
| llm | Feature 200 · Option 132 · Value 101 · Component 83 · Method 57 · Library 45 · Event 34 · Mode 25 | CONFIGURED_BY 197 · PART_OF 174 · REQUIRES 168 · DEFAULT_IS 76 · IGNORES 49 · ALTERNATIVE_TO 42 · INCOMPATIBLE_WITH 41 · REPLACED_BY 20 (= 767) |
| derived | — | MENTIONED_IN 1101 · RELATED 608 (= 1709) |

Chi phí index graph: 110 lời gọi, 120 170 / 335 024 token, **$0.0694**.

- **Tỉ lệ loại: 0%** (767/767 giữ; sai ontology 0%, sai evidence 0%). Bộ lọc khá lỏng: 703 triple (91,7%) có evidence khớp nguyên văn, **64 (8,3%)** chỉ qua nhờ nhánh "≥ 70% từ trùng". Phần lớn 64 triple này vẫn đúng (model rút gọn bằng `...`, bỏ backtick, đổi nháy cong), nhưng nhánh này cũng cho lọt **câu trích ghép** từ nhiều đoạn rời. Điểm yếu lớn hơn: `evidence_ok` chỉ kiểm tra câu trích *có trên trang*, không kiểm tra nó *chứng minh triple*. Cách siết: tách evidence theo `...` và yêu cầu từng đoạn là substring chính xác, kiểm tra head/tail có trong câu trích.
- **3 triple hữu ích:** (1) `map mode -[IGNORES]-> view3d` [features-3d-view] trả lời thẳng "3D view + map mode?"; (2) `map mode -[INCOMPATIBLE_WITH]-> Chart.layout` [basics-map-mode] và `node dragging -[INCOMPATIBLE_WITH]-> map mode` — ràng buộc rải trong câu chữ, khó tìm bằng BM25, trên graph thành cạnh có kiểu rõ; (3) `PDF export -[REQUIRES]-> PDFKit` [integrations-third-party-libraries] nắm một phía của q11 — nhưng ontology không có quan hệ biểu diễn "không cần gì", nên graph chỉ giữ phía PDFKit (một lý do graph chỉ được 0,5 ở q11).
- **1 triple sai lọt lưới:** `PDF export -[PART_OF]-> Nexus` [integrations-third-party-libraries], evidence *"Two optional features require additional libraries: ... PDF export uses PDFKit"* — nói về thư viện cần thêm, không ủng hộ `PART_OF`. Lọt vì câu trích ghép bằng `...` nhưng > 70% từ có trên trang, và `evidence_ok` không kiểm tra quan hệ. Triple anh em `map mode -[PART_OF]-> Nexus` sai cùng kiểu; `Nexus` là node chung chung nên chủ yếu tạo nhiễu. Ví dụ khác: `runs -[REPLACED_BY]-> lens` có câu trích không nhắc `lens`.

## 6. GraphRAG

**q11** (gold: pdf-export, about-security, third-party-libraries). Seeds: `ent:pdf export`, `ent:nexus`, `ent:party`, `page:…third-party-libraries`, `page:…about-security`, `page:…basics-architecture`. Subgraph **192 node / 411 cạnh**; passages: pdf-export, graph-nexus, third-party-libraries, basics-loading-data, features-chart-export, installing-…-plain-javascript → **2/3 gold**, thiếu `about-security` dù là seed. Flat top-6 có đủ **3/3 gold**. Điểm q11: wiki 1.0, mọi hệ thống khác 0.5.

- **Vì sao `about-security` rơi:** `textualize` xếp trang theo số fact được giữ có cite trang đó, không ưu tiên seed. Fact xếp bằng `_edge_score` (llm +3, cộng từ trùng câu hỏi) chủ yếu cite pdf-export, graph-nexus, third-party-libraries, nên `about-security` bị `MAX_PAGES = 6` cắt. Sửa: đưa trang seed vào passages trước.
- **`ent:party`:** LLM trích entity `party`, và regex `(?<![\w.])` trong `seeds` không coi `-` là một phần của từ nên `party` khớp trong `third-party`. `ent:nexus` (tên sản phẩm, có ở hầu hết trang) cũng là seed chung chung; vì seed luôn được mở rộng kể cả khi là hub, chúng kéo nhiều node nhiễu. Sửa: thêm `-` vào lookaround, chặn seed bậc quá lớn.
- **Bỏ hub cut-off:** **384 node / 948 cạnh** (~2×), nhưng trang được chọn và độ dài ngữ cảnh gần như không đổi (2438 → 2391 token) vì `MAX_FACTS`/`MAX_PAGES` và `_edge_score` vẫn chọn cùng các fact top đầu. Lợi ích là hiệu năng và độ bền: nới giới hạn hoặc đổi cách xếp hạng thì hub (`api-signatures` bậc 180) sẽ tràn vào context. Chưa đo được tác động lên accuracy trên corpus này.

## 7. Benchmark

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 44% | 0% | 7.45 | 1.0 | 67 / 1073 | 0.0002 | 0 |
| flat | 94% | 93% | 2.62 | 1.0 | 1052 / 218 | 0.0001 | 0 |
| agentic | 96% | 92% | 5.91 | 2.5 | 2668 / 476 | 0.0001 | 0 |
| wiki | 52% | 71% | 2.03 | 1.0 | 2405 / 162 | 0.0001 | 0 |
| graph | 84% | 82% | 2.31 | 1.0 | 2769 / 208 | 0.0001 | 0 |
| hybrid | 90% | 98% | 2.59 | 1.0 | 2945 / 243 | 0.0001 | 0 |

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 50% | 75% | **100%** | 25% | **100%** | 75% |
| conflict (n=1) | 50% | 50% | 50% | **100%** | 50% | 50% |
| cross_component (n=3) | 33% | **100%** | **100%** | 67% | 67% | **100%** |
| multi_hop (n=4) | 62% | **88%** | **88%** | 25% | 62% | 75% |
| single_hop (n=13) | 42% | **100%** | **100%** | 50% | 92% | 96% |
| unanswerable (n=2) | 25% | **100%** | **100%** | **100%** | **100%** | **100%** |

Nhóm bonus (multi_hop + cross_component + conflict, n=8): flat 88% · graph 62% · hybrid 81% → không đạt điều kiện +5.

1. **Thắng theo loại:** single_hop/cross_component — flat và agentic (câu trả lời gọn trong 1–2 chunk BM25 tìm đúng nhờ tên API); aggregation — agentic và graph (q07: agentic `open_page` đọc trọn trang centrality); conflict — chỉ wiki (q11: compiler đặt fact 3 trang cạnh nhau và viết `CONFLICT:`, hệ thống khác chỉ nêu một phía → 0,5). Wiki thua nặng single_hop vì **từ chối 11 câu có đáp án** (q03, q04, q09, q15–q19, q21–q23): mỗi trang chỉ giữ tối đa 10 fact nên chi tiết mất khi compile. Graph được 0 ở q14 vì không truy xuất được trang migration nào. Phần lớn câu mất điểm do retrieval (q14, q03, q07); riêng q11 do generator không nhận ra mâu thuẫn dù đủ trang. n của conflict/aggregation quá nhỏ nên chỉ mang tính minh họa.
2. **Recall chỉ giải thích một phần.** Cùng chiều ở mức hệ thống (wiki 71% → 52%, graph 82% → 84%, flat 93% → 94%), nhưng hybrid recall cao nhất (98%) mà accuracy thấp hơn flat. 14 lượt có recall 100% vẫn < 1 điểm (flat q07, q11; hybrid q07, q11, q17, q19; graph q19; wiki 7 câu) vì: (a) q07/q11 cần tổng hợp hoặc phát hiện mâu thuẫn; (b) recall đo **mức trang** — graph chỉ đưa 1 chunk/trang; (c) với wiki, `pages` là slug được cite trong bài compile, không đảm bảo bài còn giữ fact cần thiết. Hybrid có ngữ cảnh dài nhất (2945 token), nhiễu có thể làm loãng câu trả lời.
3. **Hòa vốn:** N\* = C_index / (c_flat − c_sys). Wiki +0,000016 USD/câu, graph +0,000032 USD/câu so với flat (0,000064) → mẫu số **âm** (context dài hơn: 2405/2769 vs 1052 token) → **không bao giờ hòa vốn**, accuracy cũng thấp hơn. Chi phí index wiki ≈ 733 câu flat, graph ≈ 1084 câu. Giá tuyệt đối rất nhỏ nên nên chọn hệ thống theo accuracy.
4. **Kiểm tra tay 5 câu — đồng ý 5/5:** flat q11 = 0,5 (chọn phía PDFKit dù recall 3/3 — lỗi generator); graph q14 = 0 (không có trang migration, recall 0/2 — lỗi retrieval); wiki q03 = 0 (retriever trả trang cài đặt/tích hợp, fact "organic, force-directed" không vào bài compile nào); hybrid q17 = 0,5 (đúng điểm, thiếu 1/3 ý; nhưng lý do "wrongly denies" hơi quá — câu trả lời chỉ nói ngữ cảnh không nêu); flat q07 = 0,5 (thiếu betweenness `directed:true`, chunk chứa nó không vào ngữ cảnh). **Thiên lệch:** judge và generator cùng là DeepSeek → có thể tự ưu tiên văn phong của mình và chung điểm mù; q17 cho thấy judge đọc câu thận trọng thành phủ nhận. Mẫu kiểm tay chỉ gồm câu bị trừ điểm, chưa kiểm tra chiều judge chấm 1,0 quá dễ.
5. **Ý nghĩa thống kê** (bootstrap 1000 lần, 95% CI): chỉ **wiki − flat** [−0,60; −0,22] và **flat − closed_book** [+0,36; +0,64] không chứa 0. agentic − flat [0,00; +0,06], hybrid − flat [−0,10; 0,00], graph − flat [−0,22; +0,02] chưa đủ bằng chứng. Bootstrap chỉ lấy mẫu lại câu hỏi, không phản ánh dao động của LLM giữa các lần chạy, nên CI thực tế còn rộng hơn.

**Giới hạn:** 25 câu, có loại chỉ n = 1–2 (một câu ±0,5 điểm làm accuracy loại đó lệch 25–50 điểm %); một lần chạy có cache, không đo được dao động của model; câu hỏi nêu thẳng tên API (có lợi cho BM25) và mâu thuẫn PDF do người ra đề cài, khó áp nguyên sang tài liệu thật; DeepSeek là model suy luận nên token ra và chi phí khác model thường; chi phí/câu chênh nhau ở mức 10⁻⁵ USD, dưới độ phân giải của bảng; giá OpenRouter thật tại 2026-12-01, chi phí index không gồm lời gọi hỏng ở lần build đầu.

## 8. Khuyến nghị

Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn **flat RAG (heading chunking + BM25) làm đường trả lời mặc định**: 94% accuracy, chi phí và latency thấp nhất (1 lời gọi, 2,6 s), và không hệ thống nào hơn nó có ý nghĩa thống kê. Agentic chỉ nên bật có chọn lọc cho câu tổng hợp hoặc khi judge đánh giá thiếu bằng chứng, vì tốn ~2,3× mà chỉ thêm 2 điểm % chưa có ý nghĩa. Compiled wiki không nên dùng để trả lời trực tiếp (kém flat 42 điểm %, CI không chứa 0), nhưng nên chạy định kỳ như **công cụ lint tài liệu** — nó là hệ thống duy nhất phát hiện mâu thuẫn PDF export (sau khi lọc báo động giả như `npm add`/`npm install`). GraphRAG chưa đáng chi phí index trên corpus 110 trang; nên xem xét lại (cùng embedding) khi tài liệu lớn hơn nhiều và câu hỏi diễn đạt lại thay vì nêu thẳng tên API.
