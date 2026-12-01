"""统一分页：允许前端用 `page_size` 控制每页条数（默认 20，上限 100）。"""
from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
