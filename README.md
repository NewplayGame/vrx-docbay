# VRX 资料库

这是 VRX Docbay 的可部署快照。`/` 是中文资料库，`/en/` 是英文资料库。页面、预览资源和下载路由沿用[现有站点](https://vrx-docbay.realdeal.workers.dev/)。文件下载由 Worker 读取项目方自己的 Cloudflare R2。

## 准备环境

- Node.js 22.12 或更新版本、npm、Python 3.11 或更新版本、Git 和 GitHub CLI。
- 具有仓库读取权限的 GitHub 账号。用 `gh auth login` 登录，并执行 `gh auth setup-git`，让 HTTPS Git 使用同一账号。
- 项目方 Cloudflare 账号已启用 Workers 与 R2，并允许部署 Worker、创建和写入 R2 对象。

## 获取快照

```bash
git clone --branch snapshot-2026-12-07 https://github.com/NewplayGame/vrx-docbay.git
cd vrx-docbay
npm ci
gh release download snapshot-2026-12-07 --repo NewplayGame/vrx-docbay --dir .docbay-media --skip-existing
python3 scripts/assets.py check
```

Release 包含截至 2026 年 12 月 7 日的 135 项原件，合计约 422 MB。附件使用 SHA-256 与扩展名命名，`originals.json` 把附件映射到实际 R2 键。脚本检查全部文件的大小和 SHA-256。若单个附件校验失败，将该文件移出 `.docbay-media/` 后重新运行下载和检查。部署后的站点直接从项目方的 R2 读取原件。

## 本地启动

```bash
python3 scripts/assets.py upload
npm run dev
```

在第二个终端执行。`--full` 会读取并校验所有原件的内容，省略时核对文件大小、下载响应与视频 Range。

```bash
python3 scripts/assets.py site http://127.0.0.1:8787 --full
```

## 部署到项目方账号

1. 在 `wrangler.jsonc` 中设置 `name` 和 `r2_buckets` 中 `FILES` 对应的 `bucket_name`。建议为新部署创建专用桶。保留 `ASSETS`、`FILES` 两个绑定名以及 `/files/*` 路由。
2. 用 `npx wrangler login` 登录项目方账号，再执行 `npx wrangler whoami` 确认目标账号。如果登录账号可管理多个 Cloudflare 账号，可在部署终端设置项目方的 `CLOUDFLARE_ACCOUNT_ID`。
3. 运行以下命令。示例使用配置中默认的桶名 `vrx-docbay`。如修改了 `bucket_name`，创建时使用同一个名字。`upload --remote` 会写入配置中的桶，重复执行会重写清单中的同名对象。

```bash
npx wrangler r2 bucket create vrx-docbay
python3 scripts/assets.py upload --remote
npm run deploy
```

使用 Wrangler 输出的 URL 进行验收。如果需要自定义域名，可以在 Cloudflare 的 Worker 设置中绑定，再对新域名执行同样的检查。

```bash
python3 scripts/assets.py site https://你的部署域名 --full
```

用桌面和手机打开首页与 `/en/`，检查语言切换、搜索、分类导航、图片放大、PDF 分页、视频播放及进度拖动。抽查 PDF、PPTX、PNG、MP4 的下载体验。

## 维护内容

| 路径 | 用途 |
| --- | --- |
| `public/index.html`、`public/en/index.html` | 中文、英文页面及预览条目 |
| `public/editorial.css`、`public/editorial.js` | 资料库样式和交互 |
| `public/brand/`、`public/fonts/`、`public/cn-preview/`、`public/read/` | 品牌、字体与预览资源 |
| `public/file-index.json`、`public/replacement-index.json` | 可下载对象与旧链接映射 |
| `src/worker.js`、`wrangler.jsonc` | Worker 下载逻辑和部署配置 |
| `originals.json` | 当前快照的原件清单与校验值 |

添加或替换物料时，先向 R2 上传原件，再更新对应语言的页面、预览和下载清单，最后部署 Worker。替换物料可使用新的 R2 键，并在 `replacement-index.json` 中把旧键直接指向当前键。更新交接快照时，同步更新 `originals.json` 和对应 GitHub Release。

部署备份需要同时保留代码提交与对应的 R2 原件。若维护期内需要回滚，可重新部署对应的版本并从该版本的素材快照恢复原件。

[Cloudflare R2 Wrangler 命令](https://developers.cloudflare.com/r2/reference/wrangler-commands/) · [Workers 静态资源与绑定](https://developers.cloudflare.com/workers/static-assets/binding/)
