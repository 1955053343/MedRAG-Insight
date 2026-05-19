import { apiBaseUrl } from '@/api/client'
import type {
  ChatEvidenceItem,
  ChatKnowledgeMatch,
  ChatReference,
  ReflectionStatusPayload,
  ReflectionTracePayload,
  ChatToolCall,
  PersonalizationRefs,
} from '@/types/chat'
import { createId } from '@/utils/ids'
import type { ChatStreamEvent } from './chat-events'
import { normalizeOpenAIChunk } from './openai-chunk'

const AgentStatus = {
  llmStart: 1,
  llmNewToken: 2,
  llmEnd: 3,
  agentAction: 4,
  agentFinish: 5,
  toolStart: 7,
  toolEnd: 8,
  error: -1,
} as const

const MsgType = {
  image: 2,
} as const

const toToolCall = (raw: Record<string, unknown>, status: ChatToolCall['status']): ChatToolCall => {
  const func = (raw.function as Record<string, unknown> | undefined) ?? {}
  return {
    id: String(raw.id ?? createId('tool')),
    name: String(func.name ?? 'unknown_tool'),
    arguments:
      typeof func.arguments === 'string'
        ? func.arguments
        : JSON.stringify(func.arguments ?? {}, null, 2),
    output: typeof raw.tool_output === 'string' ? raw.tool_output : raw.tool_output ? JSON.stringify(raw.tool_output, null, 2) : undefined,
    status,
  }
}

const parseKnowledgeMatch = (rawDoc: string, index: number): ChatKnowledgeMatch => {
  const normalized = rawDoc.replace(/\r\n/g, '\n').trim()
  const match = normalized.match(/^出处\s*\[(\d+)\]\s*\[([^\]]+)\]\(([^)]+)\)\s*([\s\S]*)$/)

  if (!match) {
    return {
      id: createId('km'),
      rank: index + 1,
      fileName: `匹配结果 ${index + 1}`,
      downloadUrl: '',
      excerpt: normalized,
    }
  }

  return {
    id: createId('km'),
    rank: Number(match[1] || index + 1),
    fileName: match[2]?.trim() || `匹配结果 ${index + 1}`,
    downloadUrl: match[3]?.trim() || '',
    excerpt: (match[4] || '').trim(),
  }
}

const parseStructuredKnowledgeMatch = (
  raw: Record<string, unknown>,
  index: number,
): ChatKnowledgeMatch => ({
  id: createId('km'),
  rank: Number(raw.rank ?? index + 1),
  fileName: String(raw.file_name ?? raw.fileName ?? `匹配结果 ${index + 1}`),
  fileType: typeof raw.file_type === 'string' ? raw.file_type : typeof raw.fileType === 'string' ? raw.fileType : undefined,
  fileExt: typeof raw.file_ext === 'string' ? raw.file_ext : typeof raw.fileExt === 'string' ? raw.fileExt : undefined,
  relativePath:
    typeof raw.relative_path === 'string'
      ? raw.relative_path
      : typeof raw.relativePath === 'string'
        ? raw.relativePath
        : undefined,
  downloadUrl: String(raw.download_url ?? raw.downloadUrl ?? ''),
  excerpt: String(raw.excerpt ?? ''),
  score:
    typeof raw.score === 'number'
      ? raw.score
      : typeof raw.score === 'string'
        ? Number(raw.score)
        : undefined,
})

export const adaptMultiChatChunk = (raw: unknown): ChatStreamEvent[] => {
  const chunk = normalizeOpenAIChunk(raw)
  const events: ChatStreamEvent[] = []

  if (chunk.error) {
    return [{ type: 'error', message: chunk.error }]
  }

  if (chunk.type === 'reflection_status' && chunk.data && typeof chunk.data === 'object') {
    const payload = chunk.data as Record<string, unknown>
    const status: ReflectionStatusPayload = {
      stage: String(payload.stage ?? 'started'),
      roundIndex:
        typeof payload.round_index === 'number'
          ? payload.round_index
          : typeof payload.roundIndex === 'number'
            ? payload.roundIndex
            : undefined,
      message: String(payload.message ?? ''),
      query: typeof payload.query === 'string' ? payload.query : undefined,
      retrievalMode:
        typeof payload.retrieval_mode === 'string'
          ? payload.retrieval_mode
          : typeof payload.retrievalMode === 'string'
            ? payload.retrievalMode
            : undefined,
      enableGraph:
        typeof payload.enable_graph === 'boolean'
          ? payload.enable_graph
          : typeof payload.enableGraph === 'boolean'
            ? payload.enableGraph
            : undefined,
      score:
        typeof payload.score === 'number'
          ? payload.score
          : typeof payload.score === 'string'
            ? Number(payload.score)
            : undefined,
    }
    return [{ type: 'reflection_status', status }]
  }

  if (chunk.type === 'reflection_trace' && chunk.data && typeof chunk.data === 'object') {
    const payload = chunk.data as Record<string, unknown>
    const rounds = Array.isArray(payload.rounds) ? payload.rounds : []
    const trace: ReflectionTracePayload = {
      bestRoundIndex:
        typeof payload.best_round_index === 'number'
          ? payload.best_round_index
          : typeof payload.bestRoundIndex === 'number'
            ? payload.bestRoundIndex
            : undefined,
      bestScore:
        typeof payload.best_score === 'number'
          ? payload.best_score
          : typeof payload.bestScore === 'number'
            ? payload.bestScore
            : undefined,
      totalRounds:
        typeof payload.total_rounds === 'number'
          ? payload.total_rounds
          : typeof payload.totalRounds === 'number'
            ? payload.totalRounds
            : undefined,
      useGraphContext:
        typeof payload.use_graph_context === 'boolean'
          ? payload.use_graph_context
          : typeof payload.useGraphContext === 'boolean'
            ? payload.useGraphContext
            : undefined,
      rounds: rounds.map((item) => {
        const row = item as Record<string, unknown>
        return {
          roundIndex:
            typeof row.round_index === 'number'
              ? row.round_index
              : Number(row.roundIndex ?? 0),
          query: String(row.query ?? row.current_query ?? ''),
          retrievalMode: String(row.retrieval_mode ?? row.retrievalMode ?? 'hybrid'),
          enableGraph:
            typeof row.enable_graph === 'boolean'
              ? row.enable_graph
              : Boolean(row.enableGraph),
          overallScore:
            typeof row.overall_score === 'number'
              ? row.overall_score
              : Number(row.overallScore ?? 0),
          reason: String(row.reason ?? ''),
          rewrittenQuery:
            typeof row.rewritten_query === 'string'
              ? row.rewritten_query
              : typeof row.rewrittenQuery === 'string'
                ? row.rewrittenQuery
                : null,
          suggestedActions: Array.isArray(row.suggested_actions)
            ? row.suggested_actions.map((x) => String(x))
            : Array.isArray(row.suggestedActions)
              ? row.suggestedActions.map((x) => String(x))
              : [],
          selectedAsFinal:
            typeof row.selected_as_final === 'boolean'
              ? row.selected_as_final
              : Boolean(row.selectedAsFinal),
          calibrated:
            typeof row.calibrated === 'boolean'
              ? row.calibrated
              : undefined,
          calibrationNotes: Array.isArray(row.calibration_notes)
            ? row.calibration_notes.map((x) => String(x))
            : Array.isArray(row.calibrationNotes)
              ? row.calibrationNotes.map((x) => String(x))
              : [],
          matchedEntities: Array.isArray(row.matched_entities)
            ? row.matched_entities.map((x) => String(x))
            : Array.isArray(row.matchedEntities)
              ? row.matchedEntities.map((x) => String(x))
              : [],
          missingEntities: Array.isArray(row.missing_entities)
            ? row.missing_entities.map((x) => String(x))
            : Array.isArray(row.missingEntities)
              ? row.missingEntities.map((x) => String(x))
              : [],
          graphRelations: Array.isArray(row.graph_relations)
            ? row.graph_relations.map((x) => String(x))
            : Array.isArray(row.graphRelations)
              ? row.graphRelations.map((x) => String(x))
              : [],
          strongGraphRelations: Array.isArray(row.strong_graph_relations)
            ? row.strong_graph_relations.map((x) => String(x))
            : Array.isArray(row.strongGraphRelations)
              ? row.strongGraphRelations.map((x) => String(x))
              : [],
        }
      }),
    }
    return [{ type: 'reflection_trace', trace }]
  }

  if (chunk.message_id) {
    events.push({ type: 'metadata', messageId: chunk.message_id })
  }

  if (Array.isArray(chunk.knowledge_matches) && chunk.knowledge_matches.length) {
    events.push({
      type: 'knowledge_matches',
      items: chunk.knowledge_matches.map((item, index) =>
        parseStructuredKnowledgeMatch((item ?? {}) as Record<string, unknown>, index),
      ),
    })
  } else if (Array.isArray(chunk.docs) && chunk.docs.length) {
    events.push({
      type: 'knowledge_matches',
      items: chunk.docs.map((doc, index) => parseKnowledgeMatch(String(doc ?? ''), index)),
    })
  }

  if (chunk.personalization_refs) {
    const refs: PersonalizationRefs = {
      profile: chunk.personalization_refs.profile as PersonalizationRefs['profile'],
      memories: (chunk.personalization_refs.memories ?? []).map((item) => ({
        id: String(item.id ?? createId('memory')),
        content: String(item.content ?? ''),
        category: typeof item.category === 'string' ? item.category : undefined,
      })),
      plans: (chunk.personalization_refs.plans ?? []).map((item) => ({
        id: String(item.id ?? createId('plan')),
        title: String(item.title ?? ''),
        status: typeof item.status === 'string' ? item.status : undefined,
        priority: typeof item.priority === 'string' ? item.priority : undefined,
        due_date: typeof item.due_date === 'string' ? item.due_date : null,
      })),
      workLogs: (chunk.personalization_refs.work_logs ?? []).map((item) => ({
        id: String(item.id ?? createId('worklog')),
        plan_id: String(item.plan_id ?? ''),
        content: typeof item.content === 'string' ? item.content : undefined,
        progress: typeof item.progress === 'string' ? item.progress : undefined,
        problem: typeof item.problem === 'string' ? item.problem : undefined,
        next_step: typeof item.next_step === 'string' ? item.next_step : undefined,
        created_at: typeof item.created_at === 'string' ? item.created_at : null,
      })),
    }
    events.push({ type: 'personalization_refs', refs })
  }

  if (chunk.memory_candidate_id) {
    events.push({ type: 'memory_candidate', candidateId: chunk.memory_candidate_id })
  }

  if (Array.isArray(chunk.evidence_mapping) && chunk.evidence_mapping.length) {
    const items: ChatEvidenceItem[] = chunk.evidence_mapping.map((item) => ({
      conclusion: item.conclusion,
      evidenceIds: item.evidence_ids,
    }))
    events.push({ type: 'evidence_map', items })
  }

  if (chunk.is_ref) {
    const content =
      typeof chunk.tool_output === 'string'
        ? chunk.tool_output
        : JSON.stringify(chunk.tool_output ?? {}, null, 2)
    const reference: ChatReference = {
      id: createId('ref'),
      title: '参考资料',
      content,
    }
    events.push({ type: 'reference', reference })
  }

  const delta = chunk.choices?.[0]?.delta
  const content = delta?.content ?? ''
  const toolCalls = delta?.tool_calls ?? []

  if (chunk.status === undefined || chunk.status === null) {
    if (content) {
      events.push({ type: 'answer_delta', delta: content })
    }
    return events
  }

  if (chunk.status === AgentStatus.error) {
    events.push({ type: 'error', message: content || 'Agent 执行失败。' })
    return events
  }

  if (chunk.status === AgentStatus.toolStart) {
    toolCalls.forEach((toolCall) => {
      events.push({
        type: 'tool_call_start',
        toolCall: toToolCall(toolCall, 'running'),
      })
    })
  }

  if (chunk.status === AgentStatus.toolEnd) {
    toolCalls.forEach((toolCall) => {
      const normalized = toToolCall(toolCall, 'done')
      events.push({
        type: 'tool_call_end',
        toolCall: normalized,
      })

      if (chunk.message_type === MsgType.image) {
        try {
          const payload = JSON.parse(normalized.output ?? '{}') as { images?: string[] }
          const imageUrls = (payload.images ?? []).map((image) =>
            image.startsWith('http') ? image : `${apiBaseUrl}/media/${image}`,
          )
          if (imageUrls.length) {
            events.push({ type: 'image_result', imageUrls })
          }
        } catch {
          // ignore malformed tool output
        }
      }
    })
  }

  if (chunk.status === AgentStatus.llmNewToken) {
    if (content) {
      events.push({ type: 'answer_delta', delta: content })
    }
  }

  if (chunk.status === AgentStatus.llmEnd) {
    events.push({ type: 'answer_done' })
  }

  if (chunk.status === AgentStatus.agentFinish) {
    if (content) {
      events.push({ type: 'answer_delta', delta: content })
    }
    events.push({ type: 'answer_done' })
  }

  return events
}
