import markdownItAttrs from 'markdown-it-attrs'
import markdownItKatex from 'markdown-it-katex'
import markdownItTaskLists from 'markdown-it-task-lists'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js'

export const markdown = new MarkdownIt({
  breaks: true,
  linkify: true,
  highlight(code: string, language: string) {
    if (language && hljs.getLanguage(language)) {
      return `<pre class="hljs"><code>${hljs.highlight(code, { language }).value}</code></pre>`
    }

    return `<pre class="hljs"><code>${markdown.utils.escapeHtml(code)}</code></pre>`
  },
})
  .use(markdownItAttrs)
  .use(markdownItTaskLists, { enabled: true, label: true })
  .use(markdownItKatex)
