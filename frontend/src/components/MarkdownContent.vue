<template>
  <div class="markdown-content">
    <div v-for="(block, index) in renderedBlocks" :key="index" class="markdown-block" v-html="block.html" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { createMarkdownRenderer } from '@/utils/markdown'
import 'highlight.js/styles/github-dark.css'

const props = defineProps<{ content: string }>()
const render = createMarkdownRenderer()
const renderedBlocks = computed(() => render(props.content || ''))
</script>

<style lang="scss" scoped>
.markdown-content {
  overflow-wrap: anywhere;
  line-height: 1.7;

  .markdown-block {
    display: contents;
  }

  :deep(> .markdown-block:first-child > :first-child) {
    margin-top: 0;
  }

  :deep(> .markdown-block:last-child > :last-child) {
    margin-bottom: 0;
  }

  :deep(p) {
    margin: 0 0 0.75em;
  }

  :deep(h1),
  :deep(h2),
  :deep(h3),
  :deep(h4),
  :deep(h5),
  :deep(h6) {
    margin: 1em 0 0.5em;
    color: var(--el-text-color-primary, #e5eaf3);
    font-weight: 650;
    line-height: 1.4;
  }

  :deep(h1) { font-size: 1.35em; }
  :deep(h2) { font-size: 1.22em; }
  :deep(h3), :deep(h4), :deep(h5), :deep(h6) { font-size: 1.08em; }

  :deep(ul),
  :deep(ol) {
    margin: 0.4em 0 0.85em;
    padding-left: 1.5em;
  }

  :deep(li + li) {
    margin-top: 0.25em;
  }

  :deep(blockquote) {
    margin: 0.75em 0;
    padding: 0.15em 0 0.15em 0.85em;
    border-left: 3px solid rgba(37, 99, 235, 0.65);
    color: var(--el-text-color-secondary, #a3adbd);
  }

  :deep(a) {
    color: var(--el-color-primary-light-3, #79bbff);
    text-decoration: underline;
    text-underline-offset: 2px;
  }

  :deep(:not(pre) > code) {
    padding: 0.12em 0.38em;
    border: 1px solid rgba(140, 150, 170, 0.18);
    border-radius: 5px;
    background: rgba(8, 15, 27, 0.5);
    color: #a5f3d3;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 0.92em;
  }

  :deep(pre) {
    max-width: 100%;
    margin: 0.8em 0;
    overflow-x: auto;
    border: 1px solid rgba(140, 150, 170, 0.2);
    border-radius: 8px;
    background: #0d1117;
    font-size: 0.9em;
    line-height: 1.55;
    tab-size: 2;
  }

  :deep(pre code) {
    display: block;
    min-width: max-content;
    padding: 12px 14px;
    color: #e6edf3;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    white-space: pre;
  }

  :deep(table) {
    display: block;
    width: max-content;
    max-width: 100%;
    margin: 0.8em 0;
    overflow-x: auto;
    border-collapse: collapse;
  }

  :deep(th),
  :deep(td) {
    padding: 7px 10px;
    border: 1px solid rgba(140, 150, 170, 0.28);
    text-align: left;
    vertical-align: top;
    white-space: nowrap;
  }

  :deep(th) {
    background: rgba(255, 255, 255, 0.06);
    color: var(--el-text-color-primary, #e5eaf3);
  }

  :deep(hr) {
    margin: 0.9em 0;
    border: 0;
    border-top: 1px solid rgba(140, 150, 170, 0.25);
  }
}
</style>
