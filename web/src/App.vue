<script setup lang="ts">
import { useRoute } from 'vue-router'

const route = useRoute()
</script>

<template>
  <el-container class="app">
    <el-header class="header">
      <div class="brand">
        ClaimPilot
        <span class="brand-sub">售后判官 · 纠纷判定工作台</span>
      </div>
      <el-menu mode="horizontal" :default-active="route.path" router :ellipsis="false" class="nav">
        <el-menu-item index="/tickets">工单</el-menu-item>
        <el-menu-item index="/reviews">复核</el-menu-item>
      </el-menu>
    </el-header>
    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<style scoped>
.app {
  min-height: 100vh;
}
.header {
  display: flex;
  align-items: center;
  gap: 32px;
  background: #1f2937;
  color: #fff;
}
.brand {
  font-size: 18px;
  font-weight: 700;
  letter-spacing: 0.5px;
  white-space: nowrap;
}
.brand-sub {
  margin-left: 12px;
  font-size: 12px;
  font-weight: 400;
  color: #9ca3af;
}
.nav {
  border-bottom: none;
  background: transparent;
}
.main {
  background: #f5f7fa;
  padding: 20px 24px;
}
</style>
