# 栖桥社区艺术馆共绘墙

值班员以当天的格表和初稿开轮。工作站从固定修订领画，先在工作副本中画擦，再逐笔把交件发给中央。带班员从原执核对每笔擦除，必要时撤回指定一笔。展务按正式修订封存印样，在继续作画后仍能复领原样。

## 运行

需要 Python 3.11 和标准库。开轮是创建业务数据的公开入口。首次启动会建立 SQLite 表，使用同一个数据库路径重新启动可继续工作。

```sh
python3 -B -m intake.http_api --db mural.sqlite3 --port 8000
python3 -B check_project.py
python3 -B -m tests.test_scenario
```

第一条命令启动监听在 `127.0.0.1` 的服务。回归入口由运行环境提供。回归与演示独立启动真实的本机 HTTP 服务，使用各自的临时数据库。演示从 `samples/open-round.json` 开轮，实测晚到擦笔、待核续办、首次受理失答、同库重开及旧样复领，并在断言后输出实测结果。

## 格画与操作

格表是有序的非空、无重复格名数组。色号为 `BLUE`、`RED`、`GREEN`，`null` 表示空格。初稿遗漏的格等同于显式填 `null`。开轮后保持已登记的格序。相同轮次与初稿参数复跑会返回原初稿修订，即使现墙已经接纳新笔。跨站可使用同一短号，各站原号独立。

每个格有画笔层。初稿在最底，中央按正式接纳画笔的顺序叠放新笔。每笔擦除在各选中格作用于工作站当时看到的栈顶原笔。工作站从固定领画层栈重放该副本的本地编辑。一次擦笔可以含空目标。工作站换领画面后，旧副本登记的原件仍可读取与上传。重复领取当前副本所用的正式修订会取回该副本。相同本地编辑原号及参数会复领当次结果。

待核擦笔仍占用自己的原号。缺少任一所见的本站原笔时，整笔保持待核，无成功原执，现墙修订保持。补件后用原交件复投，查单只读已经保存的状态。有效擦笔独立遮盖原笔，撤回一笔仅解除它自己的作用，原擦笔回执固定。正式修订、同参复领的原执以及已封存印样都可在重开后继续使用。

## JSON HTTP

POST 使用 `Content-Type: application/json` 和对象正文。GET 使用表中的查询参数，每个参数出现一次。轮次、站号、原号及格名为非空字符串，两端无空白。编辑格区为非空、无重复数组，原交件中的数组顺序属于原参。响应中的 `cells` 按公布格序排列，每项含 `cell`、`color`、`origin`。

正式修订形如 `{"scope":"formal","round":"R","seq":0}`。工作站画格有独立的本地修订，含 `scope: local`、`round`、`station`、`checkout`、`seq`，也返回所领的 `source_revision`。初稿来源形如 `{"kind":"base","round":"R","cell":"左窗"}`，工作站来源形如 `{"kind":"station","round":"R","station":"甲","id":"A"}`。

| 方法与路径 | 请求字段 | 成功结果 |
| --- | --- | --- |
| `POST /round/open` | `round`、`cells`、`base` 初稿映射 | `revision` 为原初稿修订 |
| `POST /station/checkout` | `round`、`station`、正式 `revision` | 当前工作副本画格与修订 |
| `GET /station/view` | `round`、`station` | 当前工作副本画格与修订 |
| `POST /station/edit` | `round`、`station`、`id`、`kind`、`cells`，画笔另有 `color`；收回另有 `target` | `frame`、当前笔的 `payload`、本地 `sequence` |
| `GET /station/upload` | `round`、`station`、`id` | 原登记的 `payload` |
| `POST /sync/upload` | `round`、工作站生成的 `payload` | `accepted` 原执，或 HTTP 202 `pending` 与 `missing` |
| `GET /sync/receipt` | `round`、`station`、`id` | 已存原执或待核记录 |
| `GET /wall/current` | `round` | 当前正式 `revision` 和 `cells` |
| `POST /wall/retract` | `round`、撤擦 `id`、目标 `target` 对象含 `round`、`station`、`id` | 原撤擦回执及它产生的正式修订 |
| `POST /exhibit/seal` | `round`、请求 `id`、正式 `revision` | `sample` 和原正式修订 |
| `GET /exhibit/retrieve` | `sample` | 原正式修订、有序 `cells` 和 `provenance` |

`kind` 取 `paint`、`erase` 或 `trim`。交件保留轮次、站号、原号、类别和格区。画笔交件含 `color`。擦笔交件含 `targets`，为每个选中格提供来源或 `null`。收回（`trim`）交件含 `target`（原画笔的 `{round, station, id}`）和 `original`（完整原画笔交件），其格区必须是原画笔格区的非空真子集，每支原笔只可收回一次。上传时把 `payload` 原样放进外层请求，外层 `round` 必须与交件轮次相同。正式原执带 `status: accepted` 和该次 `revision`，擦笔原执还包含逐格实际归属；收回原执另带 `target` 和布尔 `admitted_original`。查看待核记录也返回 HTTP 202，待核响应没有正式修订。印样来源摘要使用正式修订及有序印格的紧凑 UTF-8 JSON 的 SHA-256，键排序，印格顺序保持。印样中的原笔来源随格画一并复领。

全馆采用一种首纳口径，可由服务启动参数 `--admission separate|bundled`（默认 `separate`，亦可经 `MURAL_ADMISSION_POLICY` 环境变量指定）按轮配置。`separate` 口径下收回可先于原画笔确认，保留格在原笔交件前不能领画；`bundled` 口径下收回确认时一并首纳原画笔的保留格，原笔原执与收回原执指向同一正式修订。两种口径下，已收回的格都永久退出该原笔的作用范围：迟到原件、旧擦笔和撤擦都不会让该笔在这些格恢复。

非法格区、色号、来源及非正式修订返回 HTTP 400。未知轮次、修订、原号或样号返回 HTTP 404。同号异参、撤待核擦笔、用新撤擦号再次撤回同一擦笔返回 HTTP 409。错误对象的 `error` 字段给出业务错误码。每次拒绝保全已有画面、原件、原执及封存件。

例如，启动后可从样例开轮并读取正式墙面。

```sh
curl -sS -H 'Content-Type: application/json' --data-binary @samples/open-round.json http://127.0.0.1:8000/round/open
curl -sS 'http://127.0.0.1:8000/wall/current?round=R'
```
