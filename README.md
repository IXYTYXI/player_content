# 联系我们

访客自行选择身份、国家或地区、职业，留下邮箱和留言。服务端将留言保存到 SQLite。团队在 `/inbox` 登录查看，并可通过访客留下的邮箱回复。

## 本地预览

需要 Python 3.13，应用仅使用标准库。

```sh
DATA_DIR=.local-data python3 -B server.py
```

打开 `http://localhost:8080/`。如需在本地打开收件箱，在当前终端环境中设置 `INBOX_PASSWORD` 后重新启动。收件箱账户为 `admin`。

## Awesome Deploy

遵循 Awesome Deploy 开发协议 `2026-12-03-r5`，使用 Git 仓库的 `main` 分支交付。`awesome.yaml` 和 `Dockerfile` 位于仓库根目录，部署名称为 `contact`，显示名称为「联系我们」。

- 在 Awesome Deploy 的 Git 仓库入口使用 `https://github.com/IXYTYXI/player_content.git`，部署名称填 `contact`。目标平台会检查名称是否可用。
- 在部署向导中为 `INBOX_PASSWORD` 填写团队专用的强密码。通过部署地址的 `/inbox` 登录，用户名为 `admin`。正式环境通过 HTTPS 访问。
- 应用绑定 `0.0.0.0:8080`。`GET /healthz` 检查数据库表是否可读。构建仅从基础镜像复制本仓库源码，运行时不需要外部服务。
- 访客留言持久化到 `/data/contact.sqlite3`，卷名 `contact-data`，申请 50 MiB。目标平台需启用 v2 卷所要求的 XFS 硬配额。更新时保留同名卷，需要备份时由部署方通过 SQLite 备份工具另行保存。
