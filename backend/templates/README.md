# backend/templates —— 只放"覆盖用"的模板

## 为什么这里默认是空的

Django Admin 的模板**不在项目里**，而在 Django 包内：

```
backend/.venv/Lib/site-packages/django/contrib/admin/templates/admin/
├── base.html          # 最外层骨架
├── base_site.html     # 品牌区（本项目覆盖了它）
├── index.html         # 后台首页
├── change_list.html   # 列表页
├── change_form.html   # 编辑页
└── ... 共 50 个
```

`config/settings.py` 的模板配置是：

```python
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],   # ← 项目级覆盖目录，优先级最高
    "APP_DIRS": True,                   # ← 从各 app 的 templates/ 里找（含 django.contrib.admin）
    ...
}]
```

查找顺序：**`DIRS`（本项目）→ 各已安装 app 的 `templates/`（Django 自带 admin 就在这）**。
所以项目里看不到 admin 的模板是正常的——只有想改哪一块，才在那个路径下建同名文件覆盖。

## 目录约定

```
backend/templates/
└── admin/
    └── base_site.html      # 已覆盖：后台左上角品牌名 + 页面 title
```

要覆盖别的页面，保持同样的相对路径即可，例如：

| 想改什么 | 放什么文件 |
|---|---|
| 后台首页文案 | `templates/admin/index.html` |
| 列表页工具栏 | `templates/admin/change_list.html` |
| 某个模型的编辑页 | `templates/admin/tickets/ticket/change_form.html` |
| 全局样式追加 | `templates/admin/base_site.html` 里加 `{% block extrastyle %}` |

## 注意

- 覆盖文件第一行通常要 `{% extends "admin/base.html" %}`（或 `base_site.html`），只改需要改的 block，否则会丢掉 Admin 原有功能；
- 本项目 `templates/admin/base_site.html` 只改了 `title`、`branding`、`nav-global` 三个 block；
- 静态文件（Admin 的 CSS/JS）由 `django.contrib.staticfiles` 提供，不需要复制到项目里。
