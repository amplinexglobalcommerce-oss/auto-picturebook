# ChildrenBooks 自动定时 AI 绘本上架程序

这是一个本地单用户版的 `ChildrenBooks` 控制台，目标是把下面这条链路跑通：

1. 在浏览器里配置 `ChildrenBooks API Key` 和 `GLM API Key`
2. 与 `GLM-5.1` 讨论系列绘本 idea
3. 生成系列计划与每册发布任务
4. 在日历记事本中查看、拖拽改期
5. 到时间后自动调用 `ChildrenBooks API`
6. 轮询异步任务直到完成
7. 在仪表盘和任务详情里查看结果

当前版本优先保证“本地可运行、零外部依赖、主流程完整”，因此采用：

- 后端：Python 标准库 HTTP 服务
- 数据库：SQLite
- 前端：原生 HTML / CSS / JavaScript
- 调度：内置后台线程
- `ChildrenBooks`：支持 `mock` 与 `live` 两种模式

## 当前已完成

- 本地 Web 控制台
- 设置页
- Planner 对话初稿
- 系列计划预览
- 发布任务落库
- 日历记事本
- 拖拽改期
- 仪表盘统计
- `ChildrenBooks` 异步创建 + 轮询主干
- `mock` 模式下的完整演示流程

## 启动方式

在项目根目录运行：

```powershell
python -m app.childrenbooks_ai.main serve
```

默认会启动在：

```text
http://127.0.0.1:8765
```

如果你想先写入一套演示数据：

```powershell
python -m app.childrenbooks_ai.main seed-demo
```

## 使用方式

### 1. 设置页

- 输入 `ChildrenBooks API Key`
- 输入 `GLM API Key`
- 选择 `ChildrenBooks` 模式：
  - `mock`：本地模拟异步生成，适合联调
  - `live`：真实调用 `https://api.childrenbooks.online`

API Key 会同时保存在：

- 浏览器 `localStorage`
- 本地 SQLite 配置表

## 2. Planner

你可以先在聊天框输入：

```text
我想做一个公主故事系列，共 8 册，面向 4-7 岁儿童
```

然后系统会：

- 生成系列草案
- 自动填充右侧表单
- 允许你调整题材、页数、语言、风格、发布日期等参数

点击：

- `预览计划`：只预览不落库
- `保存为发布计划`：生成正式任务

## 3. 日历记事本

日历支持：

- 查看未来任务
- 查看历史任务
- 点击任务查看详情
- 直接拖拽到其他日期改期

## 4. 仪表盘

可查看：

- 已完成绘本数
- 排队任务数
- 生成中任务数
- 失败任务数
- 题材分布
- 插画风格分布
- 最近任务

## `ChildrenBooks API` 接入说明

当前后端已按你提供的规则实现：

- `POST /v1/stories`
- `GET /v1/stories/{bookId}`
- `x-api-key`
- `Idempotency-Key`
- `X-Request-Id`
- 异步轮询

请求体字段使用：

- `storyIdea`
- `ageRange`
- `style`
- `pageCount`
- `tone`
- `language`

## 目录结构

```text
app/childrenbooks_ai/
├─ childrenbooks_api.py   # ChildrenBooks API 适配层
├─ db.py                  # SQLite 数据层
├─ planner.py             # GLM 规划器占位实现
├─ runtime.py             # 应用装配
├─ services.py            # 业务逻辑
├─ web.py                 # HTTP 接口
├─ worker.py              # 后台调度与轮询
└─ static/
   ├─ index.html
   ├─ styles.css
   └─ app.js
```

## 当前限制

- `GLM-5.1` 目前还是本地 mock 规划器，接口预留好了，真实接入还没写
- UI 目前是原生前端，优先保证本地直接可跑
- 目前没有登录、多用户、通知系统

## 下一步建议

下一步最值得补的两块是：

1. 接入真实 `GLM-5.1` 对话与结构化输出
2. 把任务详情页做成更完整的绘本预览页
