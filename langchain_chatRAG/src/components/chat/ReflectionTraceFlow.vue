<template>
  <div class="h-[560px] w-full overflow-hidden rounded-2xl border border-slate-200 bg-white">
    <VueFlow
      :nodes="nodes"
      :edges="edges"
      class="h-full w-full"
      :fit-view-on-init="true"
      :nodes-draggable="false"
      :nodes-connectable="false"
      :elements-selectable="false"
      :zoom-on-scroll="true"
      :pan-on-drag="true"
      :min-zoom="0.4"
      :max-zoom="1.5"
    >
      <Background :gap="18" color="#e2e8f0" />
      <MiniMap pannable zoomable />
      <Controls />
    </VueFlow>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import dagre from '@dagrejs/dagre'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import type { Edge, Node } from '@vue-flow/core'
import { VueFlow } from '@vue-flow/core'
import type { ReflectionTracePayload } from '@/types/chat'

import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/minimap/dist/style.css'

const props = defineProps<{
  reflectionTrace: ReflectionTracePayload
  originalQuestion?: string
  threshold: number
  formatActions: (actions: string[]) => string
}>()

const buildNodeStyle = (score?: number, selected?: boolean, highlighted?: boolean): Record<string, string> => {
  if (selected) {
    return {
      background: '#dbeafe',
      border: '2px solid #2563eb',
      borderRadius: '18px',
      width: '280px',
      padding: '14px',
      color: '#0f172a',
      boxShadow: '0 12px 30px rgba(37, 99, 235, 0.16)',
    }
  }
  if (highlighted) {
    return {
      background: '#ecfeff',
      border: '1px solid #06b6d4',
      borderRadius: '18px',
      width: '280px',
      padding: '14px',
      color: '#0f172a',
    }
  }
  return {
    background: score !== undefined && score >= props.threshold ? '#ecfdf5' : '#fff7ed',
    border: score !== undefined && score >= props.threshold ? '1px solid #10b981' : '1px solid #f59e0b',
    borderRadius: '18px',
    width: '280px',
    padding: '14px',
    color: '#0f172a',
  }
}

const graphData = computed(() => {
  const nodes: Node[] = []
  const edges: Edge[] = []

  const originalQuestion = props.originalQuestion || props.reflectionTrace.rounds[0]?.query || '未记录'
  nodes.push({
    id: 'origin',
    position: { x: 0, y: 0 },
    data: {
      label: `原始问题\n${originalQuestion}`,
    },
    style: buildNodeStyle(undefined, false, true),
  })

  props.reflectionTrace.rounds.forEach((round, index) => {
    const retrieveId = `retrieve-${round.roundIndex}`
    const evaluateId = `evaluate-${round.roundIndex}`
    const rewriteId = `rewrite-${round.roundIndex}`

    nodes.push({
      id: retrieveId,
      position: { x: 0, y: 0 },
      data: {
        label:
          `第 ${round.roundIndex} 轮检索\n` +
          `模式：${round.retrievalMode}\n` +
          `图谱：${round.enableGraph ? '是' : '否'}\n` +
          `${round.query}`,
      },
      style: buildNodeStyle(round.overallScore),
    })
    nodes.push({
      id: evaluateId,
      position: { x: 0, y: 0 },
      data: {
        label:
          `第 ${round.roundIndex} 轮评价\n` +
          `评分：${round.overallScore.toFixed(2)}\n` +
          `${round.overallScore >= props.threshold ? '已达标' : '证据不足'}\n` +
          `原因：${round.reason || '无'}\n` +
          `动作：${props.formatActions(round.suggestedActions || []) || '无'}`,
      },
      style: buildNodeStyle(round.overallScore, round.selectedAsFinal),
    })

    edges.push({
      id: `edge-origin-${retrieveId}-${index}`,
      source: index === 0 ? 'origin' : `rewrite-${props.reflectionTrace.rounds[index - 1]?.roundIndex}`,
      target: retrieveId,
      label: index === 0 ? '开始检索' : '继续检索',
      animated: index > 0,
      style: { stroke: '#94a3b8' },
      labelStyle: { fill: '#475569', fontSize: '12px' },
    })
    edges.push({
      id: `edge-${retrieveId}-${evaluateId}`,
      source: retrieveId,
      target: evaluateId,
      label: '检索结果评价',
      style: { stroke: '#64748b' },
      labelStyle: { fill: '#475569', fontSize: '12px' },
    })

    if (round.rewrittenQuery && !round.selectedAsFinal) {
      nodes.push({
        id: rewriteId,
        position: { x: 0, y: 0 },
        data: {
          label:
            `问题改写\n${round.rewrittenQuery}\n` +
            `动作：${props.formatActions(round.suggestedActions || []) || '无'}`,
        },
        style: buildNodeStyle(undefined, false, true),
      })
      edges.push({
        id: `edge-${evaluateId}-${rewriteId}`,
        source: evaluateId,
        target: rewriteId,
        label: '改写并调整策略',
        style: { stroke: '#0ea5e9' },
        labelStyle: { fill: '#0369a1', fontSize: '12px' },
      })
    } else {
      nodes.push({
        id: rewriteId,
        position: { x: 0, y: 0 },
        data: {
          label: round.selectedAsFinal ? '最终采用' : '未改写',
        },
        style: buildNodeStyle(undefined, round.selectedAsFinal, true),
      })
      edges.push({
        id: `edge-${evaluateId}-${rewriteId}`,
        source: evaluateId,
        target: rewriteId,
        label: round.selectedAsFinal ? '采用本轮结果' : '结束本轮',
        style: { stroke: '#0ea5e9' },
        labelStyle: { fill: '#0369a1', fontSize: '12px' },
      })
    }
  })

  nodes.push({
    id: 'answer',
    position: { x: 0, y: 0 },
    data: { label: '生成答案' },
    style: buildNodeStyle(undefined, true, false),
  })

  const finalRound = props.reflectionTrace.rounds.find((round) => round.selectedAsFinal) || props.reflectionTrace.rounds.at(-1)
  if (finalRound) {
    edges.push({
      id: `edge-final-answer-${finalRound.roundIndex}`,
      source: `rewrite-${finalRound.roundIndex}`,
      target: 'answer',
      label: '进入生成阶段',
      animated: true,
      style: { stroke: '#2563eb' },
      labelStyle: { fill: '#1d4ed8', fontSize: '12px' },
    })
  }

  const graph = new dagre.graphlib.Graph()
  graph.setDefaultEdgeLabel(() => ({}))
  graph.setGraph({ rankdir: 'TB', nodesep: 50, ranksep: 70, marginx: 20, marginy: 20 })

  nodes.forEach((node) => graph.setNode(node.id, { width: 280, height: 120 }))
  edges.forEach((edge) => graph.setEdge(edge.source, edge.target))
  dagre.layout(graph)

  nodes.forEach((node) => {
    const layoutNode = graph.node(node.id)
    if (!layoutNode) return
    node.position = {
      x: layoutNode.x - 140,
      y: layoutNode.y - 60,
    }
  })

  return { nodes, edges }
})

const nodes = computed(() => graphData.value.nodes)
const edges = computed(() => graphData.value.edges)
</script>
