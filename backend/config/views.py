"""轻量探针与前端引导接口：不依赖 DRF 认证，用于部署与联调自检。"""
import os

from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie


def health(request):
    return JsonResponse(
        {
            "status": "ok",
            "service": "claimpilot-backend",
            "env": os.getenv("DJANGO_ENV", "dev"),
            "schema": "biz",
        }
    )


@ensure_csrf_cookie
def csrf(request):
    """给前端下发 csrftoken cookie。

    前端在 5173 启动时调一次；之后的写请求由 axios 自动带上 X-CSRFToken。
    """
    return JsonResponse({"detail": "CSRF cookie set"})
