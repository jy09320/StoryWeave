# 角色卡和世界书预览

在已绑定原作的故事中打开「资料与版本」→「角色卡与世界书」。选自己有权使用的文件，点「预览文件」。先读回退、冲突和忽略提示，再选需要的条目。开篇可以不选，最多选一个。超过 8,000 字的条目只展示前 8,000 字，选中后须同意裁剪。

点「核对所选」会向当前 Ouki 服务器重新上传同一文件，核对账号、项目、版本、文件原始字节、解析结果和选择。文件或版本变化后请重新预览。取消预览、退出该标签或关闭弹窗会清空本次选择。

**当前只支持核对。** 预览接口仅在内存中处理文件，应用不保存原件和条目，不更改正文、原作库或共享角色，不发起模型请求。正式保存、角色与内嵌书的持久关联、知情范围及触发筛选属于 T10b。

| 来源 | 预览去向 |
| --- | --- |
| `data.name`、`description`、`personality` | 本篇人物名称与资料。同名锁定设定只提示冲突 |
| `first_mes`、`alternate_greetings` | 可选开篇草稿 |
| `character_book.entries` 或独立 `entries` | 本篇条件资料。内嵌书跟随所属卡片核对，不按文件名找其他书 |

## 兼容范围与限制

- 支持 [Character Card V2](https://github.com/malfoyslastname/character-card-spec-v2/blob/main/spec_v2.md) 的 `chara_card_v2` / `2.0` 与 [Character Card V3](https://github.com/kwaroran/character-card-spec-v3/blob/main/SPEC_V3.md) 的 `chara_card_v3` / `3.0` 写作字段子集。校验格式、版本和使用的字段，允许省略与写作无关的内容。
- 读取 UTF-8 JSON 或 [PNG](https://www.w3.org/TR/png-3/) 的 `tEXt` Base64 JSON。优先校验 `ccv3`，缺失或无效时尝试 `chara`，只取一份。检查块结构与校验和，不解码像素。文件最多 8 MiB，单份 JSON 最多 1 MiB、嵌套 24 层。最多 32 个备选开篇、200 个世界书条目，每组最多 64 个关键词。
- [World Info](https://docs.sillytavern.app/usage/core-concepts/worldinfo/) 支持数组和数字 ID 索引的条目，识别 `key/keys`、`keysecondary/secondary_keys`、`constant`、`enabled/disable`。次关键词逻辑 0 至 3 分别表示至少一个、不能全部、均不、全部命中。停用、正则键、未知筛选条件等在预览中不可选。常驻条件也需要核对时点和人物知情范围。
- 仅展示纯文本。跳过系统提示、资产链接、脚本扩展、宏和装饰器。预览不会执行表达式、下载资源或把卡片作为系统消息。自部署时应关闭该接口的代理请求缓冲和请求体日志，放行至多 8 MiB 文件和 64 KiB 表单开销。

## 实现与验证

依据以上公开格式说明独立实现。未引入 SillyTavern 源码、运行时、提示模板或扫描算法。样本均为项目自制的虚构中文内容，PNG 由测试现场组装，无第三方卡片或真实用户资料。

- [后端测试](../backend/tests/test_card_import.py) 覆盖双块优先级、损坏回退、格式与大小、越权、篡改、裁剪和零写入。
- [浏览器测试](../scripts/reader-smoke.mjs) 的 `reader-assets` 使用模拟响应验证移动端预览、开篇互斥、手动同意裁剪、版本变化和取消。
