<template>
  <section class="mx-auto w-full max-w-[1040px] space-y-5 pb-6 pl-20 pr-20">
    <Transition name="toast-fade">
      <div
        v-if="activeToast"
        class="fixed right-8 top-6 z-[80] max-w-[28rem] rounded-2xl border px-4 py-3 text-sm shadow-[0_20px_60px_rgba(15,23,42,0.16)] backdrop-blur"
        :class="
          activeToast.type === 'error'
            ? 'border-rose-200 bg-rose-50/95 text-rose-700'
            : 'border-emerald-200 bg-emerald-50/95 text-emerald-700'
        "
      >
        {{ activeToast.message }}
      </div>
    </Transition>

    <section class="surface-panel-soft rounded-[28px] p-5">
      <label class="text-[16px] font-semibold text-slate-900">请选择或新建知识库：</label>
      <select
        v-model="selectedMode"
        class="mt-3 block w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-base outline-none"
      >
        <option value="">请选择知识库</option>
        <option value="__create__">新建知识库</option>
        <option v-for="kb in knowledgeBases" :key="kb.name" :value="kb.name">
          {{ kbLabel(kb) }}
        </option>
      </select>
    </section>

    <section v-if="selectedMode === '__create__'" class="surface-panel-soft rounded-[28px] p-5">
      <h3 class="text-base font-semibold text-slate-900">新建知识库</h3>
      <div class="mt-4 grid gap-4 lg:grid-cols-2">
        <label class="space-y-2">
          <span class="text-sm font-medium text-slate-700">知识库名称</span>
          <input
            v-model="createForm.knowledge_base_name"
            class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          />
        </label>
        <label class="space-y-2">
          <span class="text-sm font-medium text-slate-700">知识库类型</span>
          <select
            v-model="createForm.kb_type"
            class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          >
            <option value="generic_file">通用文件</option>
            <option value="qa_separated">QA 分离</option>
          </select>
        </label>
        <label class="space-y-2">
          <span class="text-sm font-medium text-slate-700">向量库类型</span>
          <select
            v-model="createForm.vector_store_type"
            class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          >
            <option v-for="option in vectorStoreTypeOptions" :key="option" :value="option">{{ option }}</option>
          </select>
        </label>
        <label class="space-y-2 lg:col-span-2">
          <span class="text-sm font-medium text-slate-700">知识库介绍</span>
          <textarea
            v-model="createForm.kb_info"
            rows="4"
            class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          ></textarea>
        </label>
        <label class="space-y-2">
          <span class="text-sm font-medium text-slate-700">Embedding 模型</span>
          <select
            v-model="createForm.embed_model"
            class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none"
          >
            <option v-for="option in embedModelOptions" :key="option" :value="option">{{ option }}</option>
          </select>
        </label>
      </div>
      <div
        v-if="createForm.kb_type === 'qa_separated'"
        class="mt-4 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-4 py-4 text-sm leading-6 text-emerald-800"
      >
        QA 分离知识库要求上传固定格式的 <code>question.csv</code> 和 <code>answer.csv</code>。向量化默认仅针对问题文件，答案文件会在问答阶段按 <code>question_id</code> 回填，同时问题与答案都会参与图谱构建。
      </div>
      <div class="mt-5 flex flex-wrap gap-3">
        <button class="rounded-full bg-slate-900 px-5 py-2.5 text-sm font-medium text-white" @click="submitCreateKnowledgeBase">
          创建知识库
        </button>
        <button class="rounded-full border border-slate-200 px-5 py-2.5 text-sm text-slate-600" @click="selectedMode = ''">
          取消
        </button>
      </div>
    </section>

    <template v-else-if="selectedKnowledgeBase">
      <section class="space-y-5">
        <section class="surface-panel-soft rounded-[28px] p-5">
          <label class="text-[16px] font-semibold text-slate-900">上传知识文件：</label>

          <template v-if="selectedKnowledgeBaseType === 'qa_separated'">
            <div class="mt-4 rounded-[22px] border border-emerald-200 bg-emerald-50/80 px-5 py-5 text-sm leading-6 text-emerald-900">
              当前知识库类型为 <span class="font-semibold">QA 分离</span>。上传时需要分别提供固定格式的
              <code>question.csv</code> 与 <code>answer.csv</code>。向量化默认仅针对问题文件，问答阶段按
              <code>question_id</code> 回填答案；图谱构建会同时使用问题与答案文件。
            </div>

            <div class="mt-4 grid gap-4 lg:grid-cols-2">
              <div class="rounded-[22px] border border-slate-200 bg-slate-50/70 px-5 py-5">
                <div class="flex items-center justify-between gap-4">
                  <div>
                    <div class="text-base font-semibold text-slate-900">问题文件</div>
                    <div class="mt-1 text-sm text-slate-500">固定文件名：<code>question.csv</code></div>
                  </div>
                  <input ref="qaQuestionInputRef" type="file" accept=".csv" class="hidden" @change="handleQaFileSelection($event, 'question')" />
                  <button class="rounded-2xl border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-800" @click="openQaFilePicker('question')">
                    选择问题文件
                  </button>
                </div>
                <div v-if="qaPendingQuestionFile" class="mt-4 flex items-center gap-3 rounded-2xl border border-slate-200/80 bg-white px-4 py-3 text-sm text-slate-700">
                  <component :is="pendingFileIcon(qaPendingQuestionFile.name)" class="size-4 shrink-0 text-slate-400" />
                  <span class="min-w-0 flex-1 truncate">{{ qaPendingQuestionFile.name }}</span>
                  <span class="shrink-0 text-xs text-slate-400">{{ formatFileSize(qaPendingQuestionFile.size) }}</span>
                </div>
                <button
                  class="mt-4 rounded-2xl border border-slate-200 px-5 py-3 text-sm disabled:cursor-not-allowed"
                  :class="qaPendingQuestionFile ? 'text-slate-900' : 'text-slate-400'"
                  :disabled="!qaPendingQuestionFile"
                  @click="uploadQaFile('question')"
                >
                  上传问题文件
                </button>
              </div>

              <div class="rounded-[22px] border border-slate-200 bg-slate-50/70 px-5 py-5">
                <div class="flex items-center justify-between gap-4">
                  <div>
                    <div class="text-base font-semibold text-slate-900">答案文件</div>
                    <div class="mt-1 text-sm text-slate-500">固定文件名：<code>answer.csv</code></div>
                  </div>
                  <input ref="qaAnswerInputRef" type="file" accept=".csv" class="hidden" @change="handleQaFileSelection($event, 'answer')" />
                  <button class="rounded-2xl border border-slate-300 bg-white px-4 py-2.5 text-sm text-slate-800" @click="openQaFilePicker('answer')">
                    选择答案文件
                  </button>
                </div>
                <div v-if="qaPendingAnswerFile" class="mt-4 flex items-center gap-3 rounded-2xl border border-slate-200/80 bg-white px-4 py-3 text-sm text-slate-700">
                  <component :is="pendingFileIcon(qaPendingAnswerFile.name)" class="size-4 shrink-0 text-slate-400" />
                  <span class="min-w-0 flex-1 truncate">{{ qaPendingAnswerFile.name }}</span>
                  <span class="shrink-0 text-xs text-slate-400">{{ formatFileSize(qaPendingAnswerFile.size) }}</span>
                </div>
                <button
                  class="mt-4 rounded-2xl border border-slate-200 px-5 py-3 text-sm disabled:cursor-not-allowed"
                  :class="qaPendingAnswerFile ? 'text-slate-900' : 'text-slate-400'"
                  :disabled="!qaPendingAnswerFile"
                  @click="uploadQaFile('answer')"
                >
                  上传答案文件
                </button>
              </div>
            </div>

            <div class="mt-6">
              <label class="text-[16px] font-semibold text-slate-900">请输入知识库介绍：</label>
              <textarea
                v-model="kbInfoDraft"
                rows="4"
                class="mt-3 w-full rounded-2xl border border-slate-200 bg-slate-50/70 px-4 py-4 text-base outline-none"
              ></textarea>
            </div>

            <section class="mt-6 overflow-hidden rounded-[22px] border border-slate-200/80 bg-white">
              <button
                type="button"
                class="flex min-h-[5rem] w-full items-center justify-between px-5 py-4 text-left"
                @click="fileConfigOpen = !fileConfigOpen"
              >
                <span class="text-[16px] font-semibold text-slate-900">文件处理配置</span>
                <ChevronDown class="size-5 text-slate-500 transition" :class="fileConfigOpen ? 'rotate-180' : ''" />
              </button>
              <div v-if="fileConfigOpen" class="border-t border-slate-200 px-5 pb-5 pt-4">
                <div class="grid gap-4 lg:grid-cols-3">
                  <div class="rounded-2xl bg-slate-50 px-4 py-4">
                    <div class="text-sm font-medium text-slate-700">向量化文件</div>
                    <div class="mt-2 text-base text-slate-900">仅问题文件 <code>question.csv</code></div>
                  </div>
                  <div class="rounded-2xl bg-slate-50 px-4 py-4">
                    <div class="text-sm font-medium text-slate-700">答案回填</div>
                    <div class="mt-2 text-base text-slate-900">按 <code>question_id</code> 关联答案</div>
                  </div>
                  <label class="space-y-2">
                    <span class="text-sm font-medium text-slate-800">默认回填答案数</span>
                    <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                      <input v-model.number="graphForm.max_answers_per_question" type="number" min="1" max="10" class="w-full bg-transparent text-base outline-none" />
                      <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'max_answers_per_question', -1, 1)">-</button>
                      <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'max_answers_per_question', 1, 10)">+</button>
                    </div>
                  </label>
                </div>
              </div>
            </section>

            <div class="mt-4 rounded-2xl border border-slate-200 bg-slate-50/80 px-4 py-3 text-sm leading-6 text-slate-500">
              QA 向量库重建只会基于 <code>question.csv</code>、<code>answer.csv</code> 和当前知识库配置，不会读取问答时的检索参数。
            </div>
          </template>

          <template v-else>
          <div
            class="mt-4 rounded-[22px] border border-slate-200 bg-slate-50/70 px-5 py-6"
            @dragover.prevent
            @drop.prevent="handleDropFiles"
          >
            <div class="flex flex-wrap items-center justify-between gap-4">
              <div class="flex items-center gap-4">
                <div class="flex size-12 items-center justify-center rounded-2xl bg-white text-slate-400">
                  <Upload class="size-7" />
                </div>
                <div>
                  <div class="text-[20px] font-medium leading-none text-slate-800">Drag and drop files here</div>
                  <div class="mt-3 max-w-4xl text-sm leading-6 text-slate-500">
                    Limit 200MB per file • HTML, HTM, MHTML, MD, JSON, CSV, PDF, DOCX, PPT, PPTX,
                    PNG, JPG, JPEG, BMP, EML, MSG, RST, RTF, TXT, XML, EPUB, ODT, TSV, XLSX, XLS.
                  </div>
                </div>
              </div>
              <div>
                <input ref="fileInputRef" type="file" multiple class="hidden" @change="handleFileSelection" />
                <button class="rounded-2xl border border-slate-300 bg-white px-5 py-3 text-lg text-slate-800" @click="openFilePicker">
                  Browse files
                </button>
              </div>
            </div>
            <div v-if="pendingFiles.length" class="mt-4 space-y-2">
              <div
                v-for="file in pendingFiles"
                :key="`${file.name}-${file.size}-${file.lastModified}`"
                class="flex items-center gap-3 rounded-2xl border border-slate-200/80 bg-white/90 px-4 py-3 text-sm text-slate-700"
              >
                <component :is="pendingFileIcon(file.name)" class="size-4 shrink-0 text-slate-400" />
                <span class="min-w-0 flex-1 truncate">{{ file.name }}</span>
                <span class="shrink-0 text-xs text-slate-400">{{ formatFileSize(file.size) }}</span>
              </div>
            </div>
          </div>

          <div class="mt-6">
            <label class="text-[16px] font-semibold text-slate-900">请输入知识库介绍：</label>
            <textarea
              v-model="kbInfoDraft"
              rows="4"
              class="mt-3 w-full rounded-2xl border border-slate-200 bg-slate-50/70 px-4 py-4 text-base outline-none"
            ></textarea>
          </div>

          <section class="mt-6 overflow-hidden rounded-[22px] border border-slate-200/80 bg-white">
            <button
              type="button"
              class="flex min-h-[5rem] w-full items-center justify-between px-5 py-4 text-left"
              @click="fileConfigOpen = !fileConfigOpen"
            >
              <span class="text-[16px] font-semibold text-slate-900">文件处理配置</span>
              <ChevronDown class="size-5 text-slate-500 transition" :class="fileConfigOpen ? 'rotate-180' : ''" />
            </button>
            <div v-if="fileConfigOpen" class="border-t border-slate-200 px-5 pb-5 pt-4">
              <div class="grid gap-4 lg:grid-cols-[1fr_1fr_auto]">
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">单段文本最大长度：</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="fileConfig.chunk_size" type="number" min="1" max="1000" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(fileConfig, 'chunk_size', -10, 1)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(fileConfig, 'chunk_size', 10, 1000)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">相邻文本重合长度：</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="fileConfig.chunk_overlap" type="number" min="0" :max="fileConfig.chunk_size" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(fileConfig, 'chunk_overlap', -10, 0)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(fileConfig, 'chunk_overlap', 10, fileConfig.chunk_size)">+</button>
                  </div>
                </label>
                <label class="mt-8 inline-flex items-center gap-3 text-base text-slate-900">
                  <input v-model="fileConfig.zh_title_enhance" type="checkbox" class="size-5 rounded border-slate-300" />
                  开启中文标题加强
                </label>
              </div>
            </div>
          </section>

          <div class="mt-6">
            <button
              class="rounded-2xl border border-slate-200 px-6 py-3 text-base disabled:cursor-not-allowed"
              :class="pendingFiles.length === 0 ? 'text-slate-400' : 'text-slate-900'"
              :disabled="pendingFiles.length === 0"
              @click="uploadSelectedFiles"
            >
              添加文件到知识库
            </button>
          </div>
          </template>
        </section>

        <section class="surface-panel-soft rounded-[28px] p-5">
          <section class="overflow-hidden rounded-[22px] border border-slate-200/80 bg-white">
            <button
              type="button"
              class="flex min-h-[5rem] w-full items-center justify-between px-5 py-4 text-left"
              @click="graphConfigOpen = !graphConfigOpen"
            >
              <span class="text-[16px] font-semibold text-slate-900">图谱处理配置</span>
              <ChevronDown class="size-5 text-slate-500 transition" :class="graphConfigOpen ? 'rotate-180' : ''" />
            </button>
            <div v-if="graphConfigOpen" class="border-t border-slate-200 px-5 pb-5 pt-4">
              <div class="grid gap-4 lg:grid-cols-4">
                <label class="inline-flex items-start gap-3 text-base text-slate-900">
                  <input v-model="graphForm.auto_build_graph" type="checkbox" class="mt-1 size-5 rounded border-slate-300" />
                  <span>向量化完成后自动构建图谱</span>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">图谱切分模式</span>
                  <select v-model="graphForm.split_mode" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none">
                    <option value="window">按句切分</option>
                    <option value="sentence">按句切分</option>
                  </select>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">图谱切片长度</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.graph_chunk_size" type="number" min="40" max="400" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'graph_chunk_size', -10, 40)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'graph_chunk_size', 10, 400)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">图谱切片重叠长度</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.graph_chunk_overlap" type="number" min="0" :max="graphForm.graph_chunk_size - 1" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'graph_chunk_overlap', -5, 0)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'graph_chunk_overlap', 5, graphForm.graph_chunk_size - 1)">+</button>
                  </div>
                </label>
              </div>

              <div class="mt-4 grid gap-4 lg:grid-cols-4">
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">最小图谱单元字数</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.min_unit_chars" type="number" min="5" max="200" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'min_unit_chars', -5, 5)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'min_unit_chars', 5, 200)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">每个单元最多实体数</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.top_entities_per_chunk" type="number" min="1" max="10" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'top_entities_per_chunk', -1, 1)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'top_entities_per_chunk', 1, 10)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">RELATED 最小共现次数</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.min_cooccur" type="number" min="1" max="20" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'min_cooccur', -1, 1)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'min_cooccur', 1, 20)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">相邻单元窗口</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.relation_window" type="number" min="0" max="5" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'relation_window', -1, 0)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'relation_window', 1, 5)">+</button>
                  </div>
                </label>
              </div>

              <div v-if="selectedKnowledgeBaseType === 'qa_separated'" class="mt-4 grid gap-4 lg:grid-cols-4">
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">关系抽取模式</span>
                  <select v-model="graphForm.relation_extractor_mode" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none">
                    <option value="rule">rule</option>
                    <option value="hybrid">hybrid</option>
                    <option value="cblue">cblue</option>
                  </select>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">关系置信度阈值</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.relation_confidence_threshold" type="number" min="0" max="1" step="0.01" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'relation_confidence_threshold', -0.05, 0, 1)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'relation_confidence_threshold', 0.05, 0, 1)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">答案句最大长度</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.answer_sentence_max_chars" type="number" min="40" max="400" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'answer_sentence_max_chars', -10, 40, 400)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'answer_sentence_max_chars', 10, 40, 400)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">构图使用答案数</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.max_answers_per_question" type="number" min="1" max="10" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'max_answers_per_question', -1, 1, 10)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'max_answers_per_question', 1, 1, 10)">+</button>
                  </div>
                </label>
              </div>

              <div class="mt-4 space-y-4">
                <label class="block space-y-2">
                  <span class="text-sm font-medium text-slate-800">模板词过滤（逗号分隔）</span>
                  <textarea v-model="graphForm.template_terms" rows="3" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none"></textarea>
                </label>
                <label class="block space-y-2">
                  <span class="text-sm font-medium text-slate-800">停用词过滤（逗号分隔）</span>
                  <textarea v-model="graphForm.stopwords" rows="3" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none"></textarea>
                </label>
              </div>

              <div class="mt-4 grid gap-4 lg:grid-cols-4">
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">Neo4j 地址</span>
                  <input v-model="graphForm.neo4j_uri" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none" />
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">Neo4j 用户名</span>
                  <input v-model="graphForm.neo4j_user" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none" />
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">Neo4j 数据库名</span>
                  <input v-model="graphForm.neo4j_database" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none" />
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">Neo4j 密码</span>
                  <input v-model="graphForm.neo4j_password" type="password" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-base outline-none" />
                </label>
              </div>

              <div v-if="selectedKnowledgeBaseType === 'qa_separated'" class="mt-4 grid gap-4 lg:grid-cols-2">
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">NER 模型路径</span>
                  <input v-model="graphForm.ner_model_path" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-sm outline-none" placeholder="留空使用后端默认值" />
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">关系模型路径</span>
                  <input v-model="graphForm.relation_model_path" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-sm outline-none" placeholder="留空使用后端默认值" />
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">关系 Schema 路径</span>
                  <input v-model="graphForm.relation_schema_path" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-sm outline-none" placeholder="留空使用后端默认值" />
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">CBLUE 根目录</span>
                  <input v-model="graphForm.cblue_root_path" class="w-full rounded-2xl bg-slate-50 px-4 py-3 text-sm outline-none" placeholder="留空使用后端默认值" />
                </label>
              </div>

              <div class="mt-4 grid gap-4 lg:grid-cols-3">
                <label class="inline-flex items-start gap-3 text-base text-slate-900">
                  <input v-model="graphForm.clear_existing_graph" type="checkbox" class="mt-1 size-5 rounded border-slate-300" />
                  <span>构建前清空当前知识库图谱</span>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">图谱写入批大小</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.batch_size" type="number" min="10" max="1000" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'batch_size', -10, 10)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'batch_size', 10, 1000)">+</button>
                  </div>
                </label>
                <label class="space-y-2">
                  <span class="text-sm font-medium text-slate-800">最大源切片数（0 表示全部）</span>
                  <div class="flex items-center gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                    <input v-model.number="graphForm.max_source_chunks" type="number" min="0" max="1000000" class="w-full bg-transparent text-base outline-none" />
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'max_source_chunks', -100, 0)">-</button>
                    <button class="text-xl text-slate-700" @click="stepNumber(graphForm, 'max_source_chunks', 100, 1000000)">+</button>
                  </div>
                </label>
              </div>
            </div>
          </section>

          <div class="mt-6 grid gap-4 lg:grid-cols-2">
            <button class="rounded-xl bg-blue-600 px-5 py-3 text-base font-medium text-white" @click="runBuildGraph">
              构建/更新图谱索引
            </button>
            <button class="rounded-xl border border-slate-300 bg-white px-5 py-3 text-base font-medium text-slate-900" @click="loadGraphPreview">
              刷新图谱预览/三元组
            </button>
          </div>
        </section>

        <div class="border-t border-slate-200"></div>

        <section class="space-y-4">
          <div class="text-[1.15rem] text-slate-950">
            知识库 <span class="text-green-600">{{ selectedKnowledgeBase.name }}</span> 中已有文件：
          </div>
          <div class="rounded-[20px] bg-blue-50/80 px-5 py-5 text-base text-blue-800">
            知识库中包含源文件与向量库，请从下表中选择文件后操作
          </div>

          <div class="overflow-hidden rounded-[12px] border border-slate-300 bg-white">
  <div class="kb-file-table-scroll max-h-[26rem] w-full overflow-x-scroll overflow-y-auto overscroll-x-contain pb-2">
  <table class="w-max whitespace-nowrap text-base" style="min-width: 1280px;">
                <thead class="sticky top-0 bg-slate-50 text-slate-700">
                  <tr>
                    <th class="w-16 px-4 py-3 text-left font-medium">序号</th>
                    <th class="min-w-[12rem] px-4 py-3 text-left font-medium">文档名称</th>
                    <th v-if="selectedKnowledgeBaseType === 'qa_separated'" class="min-w-[8rem] px-4 py-3 text-left font-medium">文件角色</th>
                    <th class="min-w-[9rem] px-4 py-3 text-left font-medium">文档加载器</th>
                    <th class="min-w-[9rem] px-4 py-3 text-left font-medium">分词器</th>
                    <th class="min-w-[7rem] px-4 py-3 text-left font-medium">文档数量</th>
                    <th class="min-w-[6rem] px-4 py-3 text-left font-medium">源文件</th>
                    <th class="min-w-[6rem] px-4 py-3 text-left font-medium">向量库</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(file, index) in pagedFiles"
                    :key="file.file_name"
                    class="border-t border-slate-100 transition hover:bg-slate-50"
                    :class="selectedFile?.file_name === file.file_name ? 'bg-blue-50/70' : ''"
                    @click="selectFile(file)"
                    @dblclick="openFileDocs(file)"
                  >
                    <td class="px-4 py-4 font-semibold text-slate-700">{{ fileTableRangeStart + index }}</td>
                    <td class="px-4 py-4">{{ file.file_name || '-' }}</td>
                    <td v-if="selectedKnowledgeBaseType === 'qa_separated'" class="px-4 py-4">
                      {{ qaFileRoleLabel(file) }}
                    </td>
                    <td class="px-4 py-4">{{ file.document_loader || '-' }}</td>
                    <td class="px-4 py-4">{{ file.text_splitter || '-' }}</td>
                    <td class="px-4 py-4 font-semibold text-slate-800">{{ file.docs_count ?? 0 }}</td>
                    <td class="px-4 py-4">{{ file.in_folder ? '✓' : '' }}</td>
                    <td class="px-4 py-4">{{ file.in_db ? '✓' : '' }}</td>
                  </tr>
                  <tr v-if="!files.length">
                    <td :colspan="selectedKnowledgeBaseType === 'qa_separated' ? 8 : 7" class="px-4 py-10 text-center text-slate-400">暂无文件</td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="flex flex-wrap items-center justify-end gap-4 border-t border-slate-200 px-4 py-4 text-base text-slate-700">
              <label class="flex items-center gap-2">
                <span>Page Size:</span>
                <select v-model.number="fileTable.pageSize" class="rounded-lg border border-slate-300 px-3 py-1">
                  <option v-for="size in pageSizes" :key="size" :value="size">{{ size }}</option>
                </select>
              </label>
              <span><span class="font-semibold">{{ fileRangeStart }}</span> to <span class="font-semibold">{{ fileRangeEnd }}</span> of <span class="font-semibold">{{ files.length }}</span></span>
              <button class="px-2" :disabled="fileTable.page <= 1" @click="fileTable.page = 1">|&lt;</button>
              <button class="px-2" :disabled="fileTable.page <= 1" @click="fileTable.page -= 1">&lt;</button>
              <span>Page <span class="font-semibold">{{ fileTable.page }}</span> of <span class="font-semibold">{{ fileTotalPages }}</span></span>
              <button class="px-2" :disabled="fileTable.page >= fileTotalPages" @click="fileTable.page += 1">&gt;</button>
              <button class="px-2" :disabled="fileTable.page >= fileTotalPages" @click="fileTable.page = fileTotalPages">&gt;|</button>
            </div>
          </div>

          <div class="grid gap-4 lg:grid-cols-4">
  <button
    class="rounded-2xl border border-slate-300 px-5 py-3 text-base disabled:cursor-not-allowed"
    :class="selectedFile ? 'text-slate-900' : 'text-slate-400'"
    :disabled="!selectedFile"
    @click="downloadSelectedFile"
  >
    下载选中文档
  </button>

  <button
    class="rounded-2xl border border-slate-300 px-5 py-3 text-base disabled:cursor-not-allowed"
    :class="selectedFile ? 'text-slate-900' : 'text-slate-400'"
    :disabled="!selectedFile"
    @click="updateSelectedDocs"
  >
    {{ selectedFile?.in_db ? '重新添加至向量库' : '添加至向量库' }}
  </button>

  <button
    class="rounded-2xl border border-slate-300 px-5 py-3 text-base disabled:cursor-not-allowed"
    :class="selectedFile?.in_db ? 'text-slate-900' : 'text-slate-400'"
    :disabled="!selectedFile || !selectedFile.in_db"
    @click="deleteSelectedDocs(false)"
  >
    从向量库删除
  </button>

  <button
    class="rounded-2xl bg-blue-600 px-5 py-3 text-base text-white disabled:cursor-not-allowed disabled:bg-blue-300"
    :disabled="!selectedFile"
    @click="deleteSelectedDocs(true)"
  >
    从知识库中删除
  </button>
</div>

          <div class="grid gap-4 lg:grid-cols-2">
            <button class="rounded-xl bg-blue-600 px-5 py-3 text-base font-medium text-white" @click="runRecreateVectorStore">
              依据源文件重建向量库
            </button>
            <button class="rounded-xl border border-slate-300 bg-white px-5 py-3 text-base font-medium text-slate-900" @click="removeKnowledgeBase(selectedKnowledgeBase.name)">
              删除知识库
            </button>
          </div>
        </section>

        <section v-if="selectedFile && docsLoaded" ref="docsSectionRef" class="space-y-5 border-t border-slate-200 pt-8">
          <div class="text-[1.15rem] text-slate-950">
            文件内文档列表。双击进行修改，在删除列填入 Y 可删除对应行。
          </div>

          <div class="overflow-hidden rounded-[12px] border border-slate-300 bg-white">
            <div class="max-h-[28rem] overflow-auto">
              <table class="min-w-[500px] text-base">
                <thead class="sticky top-0 bg-slate-50 text-slate-700">
                  <tr>
                    <th class="w-20 px-4 py-3 text-left font-medium">No.</th>
                    <th class="w-[800px] px-4 py-3 text-left font-medium">内容</th>
                    <th class="w-36 px-4 py-3 text-left font-medium">删除</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="(doc, index) in pagedDocs"
                    :key="doc.id || index"
                    class="border-t border-slate-100 align-top transition hover:bg-slate-50"
                  >
                    <td class="px-4 py-4 font-semibold text-slate-700">{{ docTableRangeStart + index }}</td>
                    <td
  class="px-4 py-4 align-top"
  @dblclick.stop="startEditDocContent(doc, index)"
>
  <textarea
    v-if="isEditingDocContent(doc, index)"
    v-focus
    v-model="doc.page_content"
    rows="6"
    class="min-h-[8rem] w-full resize-y rounded-xl border border-blue-300 bg-white px-3 py-2 text-base leading-6 text-slate-800 outline-none ring-4 ring-blue-50 focus:border-blue-400"
    @blur="finishEditDocContent"
    @keydown.esc.prevent="finishEditDocContent"
    @keydown.ctrl.enter.prevent="finishEditDocContent"
  ></textarea>

  <div
    v-else
    class="group min-h-[3.25rem] cursor-text rounded-xl border border-transparent px-3 py-2 transition hover:border-blue-200 hover:bg-blue-50/50"
    title="双击编辑内容"
  >
    <div class="max-h-[6rem] overflow-hidden whitespace-pre-wrap break-words text-base leading-6 text-slate-700">
      {{ doc.page_content || '-' }}
    </div>
    <div class="mt-1 text-xs text-blue-500 opacity-0 transition group-hover:opacity-100">
      双击编辑
    </div>
  </div>
</td>
                    <td class="px-4 py-4">
                      <input
                        v-model="doc.to_del"
                        class="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-base outline-none focus:border-blue-300"
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="flex flex-wrap items-center justify-end gap-4 border-t border-slate-200 px-4 py-4 text-base text-slate-700">
              <label class="flex items-center gap-2">
                <span>Page Size:</span>
                <select v-model.number="docTable.pageSize" class="rounded-lg border border-slate-300 px-3 py-1">
                  <option v-for="size in pageSizes" :key="size" :value="size">{{ size }}</option>
                </select>
              </label>
              <span><span class="font-semibold">{{ docRangeStart }}</span> to <span class="font-semibold">{{ docRangeEnd }}</span> of <span class="font-semibold">{{ editableDocs.length }}</span></span>
              <button class="px-2" :disabled="docTable.page <= 1" @click="docTable.page = 1">|&lt;</button>
              <button class="px-2" :disabled="docTable.page <= 1" @click="docTable.page -= 1">&lt;</button>
              <span>Page <span class="font-semibold">{{ docTable.page }}</span> of <span class="font-semibold">{{ docTotalPages }}</span></span>
              <button class="px-2" :disabled="docTable.page >= docTotalPages" @click="docTable.page += 1">&gt;</button>
              <button class="px-2" :disabled="docTable.page >= docTotalPages" @click="docTable.page = docTotalPages">&gt;|</button>
            </div>
          </div>

          <button class="rounded-2xl border border-slate-300 bg-white px-5 py-3 text-base text-slate-900" @click="saveDocChanges">
            保存更改
          </button>
        </section>
      </section>
    </template>

    <div
      v-if="graphPreviewOpen"
      class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/18 p-6 backdrop-blur-[2px]"
      @click.self="graphPreviewOpen = false"
    >
      <div class="surface-panel-soft flex max-h-[88vh] w-full max-w-6xl flex-col overflow-auto rounded-[32px] border border-white/70 bg-white/95 shadow-[0_28px_80px_rgba(15,23,42,0.16)]">
        <div class="flex items-start justify-between gap-4 border-b border-slate-200/80 px-7 py-6">
          <div>
            <h3 class="text-[1.35rem] font-semibold text-slate-950">图谱预览 / 三元组</h3>
            <p class="mt-1 text-sm text-slate-500">当前知识库的 Neo4j 预览数据，包含统计、实体、Chunk 和三元组。</p>
          </div>
          <button
            class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50"
            @click="graphPreviewOpen = false"
          >
            关闭
          </button>
        </div>

        <div class="px-7 py-6">
          <section class="space-y-6">
            <div class="grid gap-3 md:grid-cols-4">
              <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-slate-50 to-white px-5 py-4 shadow-sm">
                <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-400">文本块节点数</div>
                <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphSummary.chunkCount }}</div>
              </div>
              <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-slate-50 to-white px-5 py-4 shadow-sm">
                <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-400">实体节点数</div>
                <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphSummary.entityCount }}</div>
              </div>
              <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-slate-50 to-white px-5 py-4 shadow-sm">
                <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-400">提及关系边数</div>
                <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphSummary.mentionsCount }}</div>
              </div>
              <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-blue-50 to-white px-5 py-4 shadow-sm">
                <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-blue-500">关联关系边数</div>
                <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphSummary.relatedCount }}</div>
              </div>
            </div>

            <section class="overflow-hidden rounded-[24px] border border-slate-200/80 bg-white shadow-sm">
              <div class="flex flex-wrap items-start justify-between gap-4 border-b border-slate-200/80 px-5 py-5">
                <div>
                  <div class="text-base font-semibold text-slate-900">图谱数据预览</div>
                  <p class="mt-1 text-sm text-slate-500">与原网页一致：文本块示例、实体示例、关系边、三元组、图可视化。</p>
                </div>
                <label class="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600">
                  <input v-model="graphPreviewShowInternalIds" type="checkbox" class="size-4 rounded border-slate-300" />
                  显示内部 ID
                </label>
              </div>

              <div ref="graphPreviewNavRef" class="flex flex-wrap gap-2 border-b border-slate-200/80 px-5 py-4">
                <button
                  v-for="tab in graphPreviewTabs"
                  :key="tab.key"
                  class="rounded-full px-4 py-2 text-sm font-medium transition"
                  :class="graphPreviewView === tab.key ? 'bg-slate-900 text-white shadow-sm' : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'"
                  @click="graphPreviewView = tab.key"
                >
                  {{ tab.label }}
                </button>
              </div>

              <div class="px-5 py-5">
                <template v-if="graphPreviewView === 'chunks'">
                  <div class="max-h-[28rem] overflow-auto rounded-[18px] border border-slate-200">
                    <table class="min-w-full text-sm">
                      <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                        <tr>
                          <th class="px-4 py-3 text-left font-medium">文本块</th>
                          <th class="px-4 py-3 text-left font-medium">来源文件</th>
                          <th class="px-4 py-3 text-left font-medium">片段序号</th>
                          <th class="px-4 py-3 text-left font-medium">内容</th>
                          <th v-if="graphPreviewShowInternalIds" class="px-4 py-3 text-left font-medium">内部 ID</th>
                          <th v-if="graphPreviewShowInternalIds" class="px-4 py-3 text-left font-medium">父块 ID</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="(row, index) in chunkPreviewRows" :key="`${row.textBlock}-${index}`" class="border-t border-slate-100 transition hover:bg-slate-50/70">
                          <td class="px-4 py-3 align-top text-slate-800">{{ row.textBlock }}</td>
                          <td class="px-4 py-3 align-top text-slate-500">{{ row.sourceFile }}</td>
                          <td class="px-4 py-3 align-top text-slate-700">{{ row.segmentIndex }}</td>
                          <td class="px-4 py-3 align-top text-slate-700">{{ row.content }}</td>
                          <td v-if="graphPreviewShowInternalIds" class="px-4 py-3 align-top text-slate-500">{{ row.internalId || '-' }}</td>
                          <td v-if="graphPreviewShowInternalIds" class="px-4 py-3 align-top text-slate-500">{{ row.parentId || '-' }}</td>
                        </tr>
                        <tr v-if="!chunkPreviewRows.length">
                          <td :colspan="graphPreviewShowInternalIds ? 6 : 4" class="px-4 py-10 text-center text-slate-400">暂无文本块数据</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </template>

                <template v-else-if="graphPreviewView === 'entities'">
                  <div class="max-h-[24rem] overflow-auto rounded-[18px] border border-slate-200">
                    <table class="min-w-full text-sm">
                      <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                        <tr>
                          <th class="px-4 py-3 text-left font-medium">实体</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="(row, index) in entityPreviewRows" :key="`${row.entity}-${index}`" class="border-t border-slate-100 transition hover:bg-slate-50/70">
                          <td class="px-4 py-3 text-slate-800">{{ row.entity }}</td>
                        </tr>
                        <tr v-if="!entityPreviewRows.length">
                          <td class="px-4 py-10 text-center text-slate-400">暂无实体示例</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </template>

                <template v-else-if="graphPreviewView === 'relations'">
                  <div class="space-y-5">
                    <section v-if="relationTypeRows.length" class="rounded-[18px] border border-slate-200 bg-slate-50/60 p-4">
                      <div class="mb-3 text-sm font-medium text-slate-600">关系类型分布</div>
                      <div class="max-h-[14rem] overflow-auto rounded-[14px] border border-slate-200 bg-white">
                        <table class="min-w-full text-sm">
                          <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                            <tr>
                              <th class="px-4 py-3 text-left font-medium">关系类型</th>
                              <th class="px-4 py-3 text-left font-medium">数量</th>
                              <th class="px-4 py-3 text-left font-medium">占比</th>
                            </tr>
                          </thead>
                          <tbody>
                            <tr v-for="row in relationTypeRows" :key="row.relationType" class="border-t border-slate-100">
                              <td class="px-4 py-3 text-slate-800">{{ row.relationType }}</td>
                              <td class="px-4 py-3 text-slate-700">{{ row.count }}</td>
                              <td class="px-4 py-3 text-slate-500">{{ row.ratio }}</td>
                            </tr>
                          </tbody>
                        </table>
                      </div>
                    </section>

                    <div class="max-h-[28rem] overflow-auto rounded-[18px] border border-slate-200">
                      <table class="min-w-full text-sm">
                        <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                          <tr>
                            <th class="px-4 py-3 text-left font-medium">起点</th>
                            <th class="px-4 py-3 text-left font-medium">关系</th>
                            <th class="px-4 py-3 text-left font-medium">终点</th>
                            <th class="px-4 py-3 text-left font-medium">终点类型</th>
                            <th class="px-4 py-3 text-left font-medium">来源文件</th>
                            <th class="px-4 py-3 text-left font-medium">终点摘要</th>
                            <th class="px-4 py-3 text-left font-medium">权重</th>
                            <th v-if="graphPreviewShowInternalIds" class="px-4 py-3 text-left font-medium">内部终点 ID</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr v-for="(row, index) in relationEdgeRows" :key="`${row.subject}-${row.predicate}-${index}`" class="border-t border-slate-100 transition hover:bg-slate-50/70">
                            <td class="px-4 py-3 align-top text-slate-800">{{ row.subject }}</td>
                            <td class="px-4 py-3 align-top text-slate-600">{{ row.predicate }}</td>
                            <td class="px-4 py-3 align-top text-slate-800">{{ row.object }}</td>
                            <td class="px-4 py-3 align-top text-slate-500">{{ row.objectType }}</td>
                            <td class="px-4 py-3 align-top text-slate-500">{{ row.sourceFile }}</td>
                            <td class="px-4 py-3 align-top text-slate-500">{{ row.objectSummary }}</td>
                            <td class="px-4 py-3 align-top text-slate-700">{{ row.weight }}</td>
                            <td v-if="graphPreviewShowInternalIds" class="px-4 py-3 align-top text-slate-500">{{ row.internalObjectId || '-' }}</td>
                          </tr>
                          <tr v-if="!relationEdgeRows.length">
                            <td :colspan="graphPreviewShowInternalIds ? 8 : 7" class="px-4 py-10 text-center text-slate-400">暂无关系边数据</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </div>
                </template>

                <template v-else-if="graphPreviewView === 'triples'">
                  <div class="space-y-4">
                    <div class="max-h-[28rem] overflow-auto rounded-[18px] border border-slate-200">
                      <table class="min-w-full text-sm">
                        <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                          <tr>
                            <th class="px-4 py-3 text-left font-medium">起点</th>
                            <th class="px-4 py-3 text-left font-medium">关系</th>
                            <th class="px-4 py-3 text-left font-medium">终点</th>
                            <th class="px-4 py-3 text-left font-medium">终点类型</th>
                            <th class="px-4 py-3 text-left font-medium">来源文件</th>
                            <th class="px-4 py-3 text-left font-medium">终点摘要</th>
                            <th class="px-4 py-3 text-left font-medium">权重</th>
                            <th v-if="graphPreviewShowInternalIds" class="px-4 py-3 text-left font-medium">内部终点 ID</th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr v-for="(row, index) in triplePreviewRows" :key="`${row.subject}-${row.predicate}-${index}`" class="border-t border-slate-100 transition hover:bg-slate-50/70">
                            <td class="px-4 py-3 align-top text-slate-800">{{ row.subject }}</td>
                            <td class="px-4 py-3 align-top text-slate-600">{{ row.predicate }}</td>
                            <td class="px-4 py-3 align-top text-slate-800">{{ row.object }}</td>
                            <td class="px-4 py-3 align-top text-slate-500">{{ row.objectType }}</td>
                            <td class="px-4 py-3 align-top text-slate-500">{{ row.sourceFile }}</td>
                            <td class="px-4 py-3 align-top text-slate-500">{{ row.objectSummary }}</td>
                            <td class="px-4 py-3 align-top text-slate-700">{{ row.weight }}</td>
                            <td v-if="graphPreviewShowInternalIds" class="px-4 py-3 align-top text-slate-500">{{ row.internalObjectId || '-' }}</td>
                          </tr>
                          <tr v-if="!triplePreviewRows.length">
                            <td :colspan="graphPreviewShowInternalIds ? 8 : 7" class="px-4 py-10 text-center text-slate-400">暂无三元组数据</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>

                    <button
                      class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm text-slate-600 transition hover:border-slate-300 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                      :disabled="!triplePreviewRows.length"
                      @click="downloadTriplesCsv"
                    >
                      下载三元组 CSV
                    </button>
                  </div>
                </template>

                <template v-else>
                  <div v-if="!graphFocusEntities.length" class="rounded-[18px] border border-slate-200 bg-slate-50 px-5 py-8 text-center text-slate-500">
                    当前没有可视化的图谱数据。
                  </div>
                  <div v-else class="space-y-4">
                    <div class="grid gap-4 md:grid-cols-[1.2fr,1fr,1fr]">
                      <label class="space-y-2">
                        <span class="text-sm font-medium text-slate-700">中心实体</span>
                        <select v-model="graphFocusEntity" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none">
                          <option v-for="entity in graphFocusEntities" :key="entity" :value="entity">{{ entity }}</option>
                        </select>
                      </label>
                      <label class="space-y-2">
                        <span class="flex items-center justify-between text-sm font-medium text-slate-700">
                          <span>显示关联实体数</span>
                          <span>{{ graphRelatedLimit }}</span>
                        </span>
                        <input v-model.number="graphRelatedLimit" type="range" min="0" :max="Math.max(graphFocusEntities.length, 1)" class="w-full accent-blue-600" />
                      </label>
                      <label class="space-y-2">
                        <span class="flex items-center justify-between text-sm font-medium text-slate-700">
                          <span>显示关联文本块数</span>
                          <span>{{ graphMentionLimit }}</span>
                        </span>
                        <input v-model.number="graphMentionLimit" type="range" min="0" max="30" class="w-full accent-blue-600" />
                      </label>
                    </div>

                    <div
  ref="graphD3RootRef"
  class="h-[34rem] w-full overflow-hidden rounded-[22px] border border-slate-200 bg-gradient-to-br from-slate-50 to-white"
/>

                    <div class="space-y-1 text-sm text-slate-500">
                      <p>中心实体默认位于中间；支持切换中心实体，并通过滑块控制关联实体与文本块数量。</p>
                      <p>红色为中心实体，粉色为关联实体，蓝色为实体提及的文本块。</p>
                    </div>
                  </div>
                </template>
              </div>
            </section>
          </section>

          <div v-if="false" class="grid gap-3 md:grid-cols-4">
            <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-slate-50 to-white px-5 py-4 shadow-sm">
              <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-400">Chunks</div>
              <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphPreviewData.chunks_count }}</div>
            </div>
            <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-slate-50 to-white px-5 py-4 shadow-sm">
              <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-400">Entities</div>
              <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphPreviewData.entities_count }}</div>
            </div>
            <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-slate-50 to-white px-5 py-4 shadow-sm">
              <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-slate-400">Mentions</div>
              <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphPreviewData.mentions_count }}</div>
            </div>
            <div class="rounded-[22px] border border-slate-200/80 bg-gradient-to-br from-blue-50 to-white px-5 py-4 shadow-sm">
              <div class="text-[11px] font-semibold uppercase tracking-[0.22em] text-blue-500">Triples</div>
              <div class="mt-3 text-3xl font-semibold text-slate-950">{{ graphPreviewData.triples.length }}</div>
            </div>
          </div>

          <div v-if="false" class="mt-6 grid gap-5 xl:grid-cols-[1.25fr,0.75fr]">
            <section class="overflow-hidden rounded-[24px] border border-slate-200/80 bg-white shadow-sm">
              <div class="border-b border-slate-200 px-5 py-4 text-base font-semibold text-slate-900">三元组预览</div>
              <div class="max-h-[24rem] overflow-auto">
                <table class="min-w-full text-sm">
                  <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                    <tr>
                      <th class="px-4 py-3 text-left font-medium">Subject</th>
                      <th class="px-4 py-3 text-left font-medium">Predicate</th>
                      <th class="px-4 py-3 text-left font-medium">Object</th>
                      <th class="px-4 py-3 text-left font-medium">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr
                      v-for="(triple, index) in graphPreviewData.triples"
                      :key="`${triple.subject}-${triple.predicate}-${index}`"
                      class="border-t border-slate-100 transition hover:bg-slate-50/70"
                    >
                      <td class="px-4 py-3 align-top text-slate-800">{{ triple.subject || '-' }}</td>
                      <td class="px-4 py-3 align-top text-slate-600">{{ triple.predicate || '-' }}</td>
                      <td class="px-4 py-3 align-top text-slate-800">{{ triple.object || '-' }}</td>
                      <td class="px-4 py-3 align-top text-slate-500">{{ triple.object_source || '-' }}</td>
                    </tr>
                    <tr v-if="!graphPreviewData.triples.length">
                      <td colspan="4" class="px-4 py-10 text-center text-slate-400">暂无三元组数据</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <div class="space-y-5">
              <section class="overflow-hidden rounded-[24px] border border-slate-200/80 bg-white shadow-sm">
                <div class="border-b border-slate-200 px-5 py-4 text-base font-semibold text-slate-900">实体预览</div>
                <div class="max-h-[16rem] overflow-auto">
                  <table class="min-w-full text-sm">
                    <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                      <tr>
                        <th class="px-4 py-3 text-left font-medium">实体</th>
                        <th class="px-4 py-3 text-left font-medium">类型</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(entity, index) in graphPreviewData.entities"
                        :key="`${entity.entity}-${index}`"
                        class="border-t border-slate-100 transition hover:bg-slate-50/70"
                      >
                        <td class="px-4 py-3 text-slate-800">{{ entity.entity || '-' }}</td>
                        <td class="px-4 py-3 text-slate-500">{{ entity.entity_type || '-' }}</td>
                      </tr>
                      <tr v-if="!graphPreviewData.entities.length">
                        <td colspan="2" class="px-4 py-8 text-center text-slate-400">暂无实体节点</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </section>

              <section class="overflow-hidden rounded-[24px] border border-slate-200/80 bg-white shadow-sm">
                <div class="border-b border-slate-200 px-5 py-4 text-base font-semibold text-slate-900">Chunk 预览</div>
                <div class="max-h-[16rem] overflow-auto">
                  <table class="min-w-full text-sm">
                    <thead class="sticky top-0 bg-slate-50/95 text-slate-600 backdrop-blur">
                      <tr>
                        <th class="px-4 py-3 text-left font-medium">Chunk ID</th>
                        <th class="px-4 py-3 text-left font-medium">Source</th>
                        <th class="px-4 py-3 text-left font-medium">Content</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr
                        v-for="(chunk, index) in graphPreviewData.chunks"
                        :key="`${chunk.chunk_id}-${index}`"
                        class="border-t border-slate-100 transition hover:bg-slate-50/70"
                      >
                        <td class="px-4 py-3 align-top text-slate-800">{{ chunk.chunk_id || '-' }}</td>
                        <td class="px-4 py-3 align-top text-slate-500">{{ chunk.source || '-' }}</td>
                        <td class="px-4 py-3 align-top text-slate-700">{{ chunk.content || '-' }}</td>
                      </tr>
                      <tr v-if="!graphPreviewData.chunks.length">
                        <td colspan="3" class="px-4 py-8 text-center text-slate-400">暂无 Chunk 数据</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import * as d3 from 'd3'
import { ChevronDown, FileCode2, FileImage, FileJson, FileSpreadsheet, FileText, Upload } from 'lucide-vue-next'
import { listKnowledgeBases, type KnowledgeBaseItem } from '@/api/knowledge-base'
import {
  buildKnowledgeGraph,
  createKnowledgeBase,
  deleteKnowledgeBase,
  getKnowledgeBaseCreateOptions,
  deleteKnowledgeBaseDocs,
  getKnowledgeBaseDownloadUrl,
  getKnowledgeGraphRecommendation,
  listKnowledgeBaseFiles,
  previewKnowledgeGraph,
  recreateQaKnowledgeBaseVectorStore,
  recreateKnowledgeBaseVectorStore,
  searchKnowledgeBaseDocs,
  updateKnowledgeBaseDocs,
  updateKnowledgeBaseInfo,
  uploadQaKnowledgeBaseDoc,
  uploadKnowledgeBaseDocs,
  type KnowledgeBaseDocItem,
  type KnowledgeBaseFileItem,
} from '@/api/knowledge-base-admin'


type TableState = { page: number; pageSize: number }

interface EditableDoc extends KnowledgeBaseDocItem {
  to_del?: string
}

interface GraphPreviewChunk {
  chunk_id?: string
  source?: string
  content?: string
}

interface GraphPreviewEntity {
  entity?: string
  entity_type?: string
}

interface GraphPreviewTriple {
  subject?: string
  predicate?: string
  object?: string
  object_source?: string
  confidence?: number | string
  weight?: number | string
}

interface GraphPreviewChunkMeta {
  display_label: string
  source_name: string
  graph_unit_index: number
  content_preview: string
  content: string
  parent_chunk_id: string
}

interface ChunkPreviewRow {
  textBlock: string
  sourceFile: string
  segmentIndex: number
  content: string
  internalId?: string
  parentId?: string
}

interface EntityPreviewRow {
  entity: string
}

interface RelationTypeRow {
  relationType: string
  count: number
  ratio: string
}

interface EdgePreviewRow {
  subject: string
  predicate: string
  object: string
  objectType: string
  sourceFile: string
  objectSummary: string
  weight: number
  internalObjectId?: string
}

interface GraphNodeView {
  id: string
  label: string
  type: 'center' | 'entity' | 'chunk'
  x: number
  y: number
  subtitle?: string
  contentPreview?: string
  order?: 0 | 1 | 2
}



interface GraphLayoutLink {
  sourceId: string
  targetId: string
  predicate: string
}

interface D3GraphNode extends d3.SimulationNodeDatum {
  id: string
  label: string
  type: 'center' | 'entity' | 'chunk'
  subtitle?: string
  contentPreview?: string
  order?: 0 | 1 | 2
  radius: number
  targetX: number
  targetY: number
}

interface D3GraphLink extends d3.SimulationLinkDatum<D3GraphNode> {
  source: string | D3GraphNode
  target: string | D3GraphNode
  predicate: string
}

interface GraphPreviewData {
  chunks_count: number
  entities_count: number
  mentions_count: number
  related_count: number
  chunks: GraphPreviewChunk[]
  entities: GraphPreviewEntity[]
  mentions: GraphPreviewTriple[]
  related: GraphPreviewTriple[]
  triples: GraphPreviewTriple[]
}

interface ToastState {
  type: 'success' | 'error'
  message: string
}

const error = ref('')
const successMessage = ref('')
const toastTimer = ref<number | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const qaQuestionInputRef = ref<HTMLInputElement | null>(null)
const qaAnswerInputRef = ref<HTMLInputElement | null>(null)
const docsSectionRef = ref<HTMLElement | null>(null)
const graphPreviewNavRef = ref<HTMLElement | null>(null)

const graphD3RootRef = ref<HTMLDivElement | null>(null)
const graphPreviewOpen = ref(false)
const graphPreviewView = ref<'chunks' | 'entities' | 'relations' | 'triples' | 'graph'>('chunks')
const graphPreviewShowInternalIds = ref(false)
const graphFocusEntity = ref('')
const graphRelatedLimit = ref(8)
const graphMentionLimit = ref(10)

let graphD3Simulation: d3.Simulation<D3GraphNode, D3GraphLink> | null = null

const graphPreviewData = ref<GraphPreviewData>({
  chunks_count: 0,
  entities_count: 0,
  mentions_count: 0,
  related_count: 0,
  chunks: [],
  entities: [],
  mentions: [],
  related: [],
  triples: [],
})
const knowledgeBases = ref<Array<{ name: string; raw: KnowledgeBaseItem | string }>>([])
const vectorStoreTypeOptions = ref<string[]>(['faiss', 'milvus', 'pg', 'chromadb', 'es', 'zilliz', 'relyt'])
const embedModelOptions = ref<string[]>(['quentinz/bge-large-zh-v1.5'])
const selectedMode = ref('')
const files = ref<KnowledgeBaseFileItem[]>([])
const selectedFile = ref<KnowledgeBaseFileItem | null>(null)
const pendingFiles = ref<File[]>([])
const qaPendingQuestionFile = ref<File | null>(null)
const qaPendingAnswerFile = ref<File | null>(null)
const docsLoaded = ref(false)
const editableDocs = ref<EditableDoc[]>([])

const pageSizes = [10, 20, 50, 100]
const fileTable = reactive<TableState>({ page: 1, pageSize: 10 })
const docTable = reactive<TableState>({ page: 1, pageSize: 10 })

const fileConfigOpen = ref(true)
const graphConfigOpen = ref(false)

const createForm = reactive({
  knowledge_base_name: '',
  kb_type: 'generic_file' as 'generic_file' | 'qa_separated',
  vector_store_type: 'faiss',
  kb_info: '',
  embed_model: 'quentinz/bge-large-zh-v1.5',
})

const kbInfoDraft = ref('')

const fileConfig = reactive({
  chunk_size: 750,
  chunk_overlap: 150,
  zh_title_enhance: false,
})

const graphForm = reactive({
  auto_build_graph: true,
  split_mode: 'window' as 'window' | 'sentence',
  relation_extractor_mode: 'hybrid' as 'rule' | 'hybrid' | 'cblue',
  relation_confidence_threshold: 0.6,
  graph_chunk_size: 120,
  graph_chunk_overlap: 20,
  min_unit_chars: 10,
  top_entities_per_chunk: 5,
  min_cooccur: 2,
  relation_window: 0,
  answer_sentence_max_chars: 140,
  max_answers_per_question: 2,
  template_terms:
    '患者提问, 医生解答, 医生回答, 问题描述, 病情描述, 解答1, 解答2, 解答3, 指导意见, 建议, 您好, 你好, text',
  stopwords:
    '患者, 提问, 医生, 解答, 回答, 描述, 建议, 您好, 你好, 意见, 指导, 情况, 问题, 可能, 一般, 这种, 可以, 需要, text',
  neo4j_uri: 'bolt://127.0.0.1:7687',
  neo4j_user: 'neo4j',
  neo4j_database: 'neo4j',
  neo4j_password: '',
  clear_existing_graph: true,
  batch_size: 200,
  max_source_chunks: 0,
  relation_model_path:
    'F:\\biyesheji\\yuanma\\Langchain-Chatchat\\libs\\chatchat-server\\models\\medical_ie\\relation\\finetuned\\ie\\medbert-kd-chinese',
  relation_schema_path:
    'F:\\biyesheji\\yuanma\\Langchain-Chatchat\\libs\\chatchat-server\\models\\medical_ie\\datasets\\CBLUE-main\\CBLUE-main\\CBLUEDatasets\\CMeIE\\schema.json',
  cblue_root_path:
    'F:\\biyesheji\\yuanma\\Langchain-Chatchat\\libs\\chatchat-server\\models\\medical_ie\\datasets\\CBLUE-main\\CBLUE-main',
  ner_model_path:
    'F:\\biyesheji\\yuanma\\Langchain-Chatchat\\libs\\chatchat-server\\models\\medical_ie\\ner\\bert-base-chinese-medical-ner',
})

const selectedKnowledgeBase = computed(() =>
  knowledgeBases.value.find((item) => item.name === selectedMode.value),
)

const selectedKnowledgeBaseInfo = computed<Record<string, unknown> | null>(() => {
  const raw = selectedKnowledgeBase.value?.raw
  return raw && typeof raw !== 'string' ? raw : null
})

const selectedKnowledgeBaseType = computed<'generic_file' | 'qa_separated'>(() =>
  String(selectedKnowledgeBaseInfo.value?.kb_type || 'generic_file') === 'qa_separated'
    ? 'qa_separated'
    : 'generic_file',
)

const kbLabel = (kb: { name: string; raw: Record<string, unknown> | string }) => {
  const raw = typeof kb.raw === 'string' ? {} : kb.raw
  const vsType = String(raw.vs_type || 'faiss')
  const embedModel = String(raw.embed_model || createForm.embed_model)
  return `${kb.name} (${vsType} @ ${embedModel})`
}

const activeToast = computed<ToastState | null>(() => {
  if (error.value) {
    return { type: 'error', message: error.value }
  }
  if (successMessage.value) {
    return { type: 'success', message: successMessage.value }
  }
  return null
})

const formatFileSize = (bytes: number) => {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0B'
  const units = ['B', 'KB', 'MB', 'GB']
  let value = bytes
  let index = 0
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024
    index += 1
  }
  return `${value.toFixed(index === 0 ? 0 : 1)}${units[index]}`
}

const pendingFileIcon = (fileName: string) => {
  const ext = String(fileName.split('.').pop() || '').toLowerCase()
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp'].includes(ext)) return FileImage
  if (['json', 'jsonl'].includes(ext)) return FileJson
  if (['csv', 'xls', 'xlsx', 'tsv'].includes(ext)) return FileSpreadsheet
  if (['py', 'js', 'ts', 'java', 'cpp', 'c', 'go', 'rs'].includes(ext)) return FileCode2
  return FileText
}
const getRawFileRole = (file: KnowledgeBaseFileItem) => {
  const raw = file as KnowledgeBaseFileItem & {
    file_role?: string
    fileRole?: string
    role?: string
    raw?: Record<string, unknown>
    metadata?: Record<string, unknown>
  }

  return String(
    raw.file_role ||
      raw.fileRole ||
      raw.role ||
      raw.raw?.file_role ||
      raw.raw?.fileRole ||
      raw.metadata?.file_role ||
      '',
  ).trim()
}

const qaFileRoleLabel = (file: KnowledgeBaseFileItem) => {
  const role = getRawFileRole(file)

  if (role) return role

  return '-'
}


const extractBackendErrorMessage = (raw: string, fallback: string) => {
  const text = String(raw || '').trim()
  if (!text) return fallback
  const failed = text.match(/failed:\s*(.+)$/im)
  if (failed?.[1]) return failed[1].trim()
  const errorLine = text.match(/error[:：]\s*(.+)$/im)
  if (errorLine?.[1]) return errorLine[1].trim()
  if (/traceback/i.test(text)) return fallback
  return text.length > 220 ? `${text.slice(0, 220)}...` : text
}

const fileTotalPages = computed(() => Math.max(1, Math.ceil(files.value.length / fileTable.pageSize)))
const pagedFiles = computed(() => {
  const start = (fileTable.page - 1) * fileTable.pageSize
  return files.value.slice(start, start + fileTable.pageSize)
})
const fileRangeStart = computed(() => (files.value.length ? (fileTable.page - 1) * fileTable.pageSize + 1 : 0))
const fileTableRangeStart = computed(() => (fileTable.page - 1) * fileTable.pageSize + 1)
const fileRangeEnd = computed(() => Math.min(fileTable.page * fileTable.pageSize, files.value.length))

const docTotalPages = computed(() => Math.max(1, Math.ceil(editableDocs.value.length / docTable.pageSize)))
const pagedDocs = computed(() => {
  const start = (docTable.page - 1) * docTable.pageSize
  return editableDocs.value.slice(start, start + docTable.pageSize)
})
const docRangeStart = computed(() => (editableDocs.value.length ? (docTable.page - 1) * docTable.pageSize + 1 : 0))
const docTableRangeStart = computed(() => (docTable.page - 1) * docTable.pageSize + 1)
const docRangeEnd = computed(() => Math.min(docTable.page * docTable.pageSize, editableDocs.value.length))

const editingDocContentKey = ref('')

const getDocContentEditKey = (doc: KnowledgeBaseDocItem & { to_del?: string }, index: number) => {
  return String(doc.id || `${docTable.page}-${index}`)
}

const isEditingDocContent = (doc: KnowledgeBaseDocItem & { to_del?: string }, index: number) => {
  return editingDocContentKey.value === getDocContentEditKey(doc, index)
}

const startEditDocContent = async (doc: KnowledgeBaseDocItem & { to_del?: string }, index: number) => {
  editingDocContentKey.value = getDocContentEditKey(doc, index)
  await nextTick()
}

const finishEditDocContent = () => {
  editingDocContentKey.value = ''
}

const vFocus = {
  mounted: (el: HTMLTextAreaElement) => {
    requestAnimationFrame(() => {
      el.focus()
      el.selectionStart = el.value.length
      el.selectionEnd = el.value.length
    })
  },
}

watch(
  () => docTable.page,
  () => {
    editingDocContentKey.value = ''
  },
)

const graphPreviewTabs = [
  { key: 'chunks' as const, label: '文本块示例' },
  { key: 'entities' as const, label: '实体示例' },
  { key: 'relations' as const, label: '关系边' },
  { key: 'triples' as const, label: '三元组' },
  { key: 'graph' as const, label: '图可视化' },
]

const truncateText = (value: string, length = 72) => {
  const text = String(value || '')
  return text.length > length ? `${text.slice(0, length)}...` : text
}

const sourceDisplayName = (value: string) => {
  const text = String(value || '').trim()
  if (!text) return '-'
  const parts = text.split(/[\\/]/)
  return parts[parts.length - 1] || text
}

const graphChunkLookup = computed<Record<string, GraphPreviewChunkMeta>>(() => {
  const lookup: Record<string, GraphPreviewChunkMeta> = {}
  graphPreviewData.value.chunks.forEach((chunk, index) => {
    const chunkId = String(chunk.chunk_id || '')
    if (!chunkId) return
    const sourceName = sourceDisplayName(chunk.source || '')
    const graphUnitIndex = index + 1
    lookup[chunkId] = {
      display_label: `${sourceName} / 片段 ${graphUnitIndex}`,
      source_name: sourceName,
      graph_unit_index: graphUnitIndex,
      content_preview: truncateText(String(chunk.content || ''), 72),
      content: String(chunk.content || ''),
      parent_chunk_id: '',
    }
  })
  return lookup
})

const graphSummary = computed(() => ({
  chunkCount: Number(graphPreviewData.value.chunks_count || 0),
  entityCount: Number(graphPreviewData.value.entities_count || 0),
  mentionsCount: Number(graphPreviewData.value.mentions_count || 0),
  relatedCount: Number(graphPreviewData.value.related_count || 0),
}))

const chunkPreviewRows = computed<ChunkPreviewRow[]>(() =>
  graphPreviewData.value.chunks.map((chunk, index) => ({
    textBlock: `${sourceDisplayName(chunk.source || '')} / 片段 ${index + 1}`,
    sourceFile: sourceDisplayName(chunk.source || ''),
    segmentIndex: index + 1,
    content: String(chunk.content || ''),
    internalId: String(chunk.chunk_id || ''),
    parentId: '',
  })),
)

const entityPreviewRows = computed<EntityPreviewRow[]>(() =>
  graphPreviewData.value.entities
    .map((item) => ({ entity: String(item.entity || '').trim() }))
    .filter((item) => item.entity),
)

const relationTypeRows = computed<RelationTypeRow[]>(() => {
  const counter = new Map<string, number>()
  graphPreviewData.value.triples.forEach((row) => {
    const predicate = String(row.predicate || '').trim()
    if (!predicate) return
    counter.set(predicate, (counter.get(predicate) || 0) + 1)
  })
  const total = Array.from(counter.values()).reduce((sum, value) => sum + value, 0)
  return Array.from(counter.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([relationType, count]) => ({
      relationType,
      count,
      ratio: total ? `${((count / total) * 100).toFixed(1)}%` : '0.0%',
    }))
})

const buildEdgePreviewRows = (rows: GraphPreviewTriple[]): EdgePreviewRow[] =>
  rows.map((row) => {
    const predicate = String(row.predicate || '')
    const subject = String(row.subject || '')
    const objectRaw = String(row.object || '')
    const weight = Number(row.weight || 1)

    if (predicate === 'MENTIONS') {
      const chunkMeta = graphChunkLookup.value[objectRaw]
      return {
        subject,
        predicate,
        object: chunkMeta?.display_label || '文本块',
        objectType: '文本块',
        sourceFile: chunkMeta?.source_name || sourceDisplayName(String(row.object_source || '')),
        objectSummary: chunkMeta?.content_preview || '-',
        weight,
        internalObjectId: objectRaw,
      }
    }

    return {
      subject,
      predicate,
      object: objectRaw,
      objectType: '实体',
      sourceFile: row.object_source ? sourceDisplayName(String(row.object_source || '')) : '-',
      objectSummary: '-',
      weight,
      internalObjectId: objectRaw,
    }
  })

const relationEdgeRows = computed<EdgePreviewRow[]>(() =>
  buildEdgePreviewRows([...graphPreviewData.value.mentions, ...graphPreviewData.value.related]),
)

const triplePreviewRows = computed<EdgePreviewRow[]>(() => buildEdgePreviewRows(graphPreviewData.value.triples))

const graphFocusEntities = computed<string[]>(() => {
  const degree = new Map<string, number>()
  graphPreviewData.value.triples.forEach((row) => {
    const predicate = String(row.predicate || '').trim().toUpperCase()
    const subject = String(row.subject || '').trim()
    const object = String(row.object || '').trim()
    if (predicate === 'MENTIONS') {
      if (subject) degree.set(subject, (degree.get(subject) || 0) + 1)
      return
    }
    if (subject) degree.set(subject, (degree.get(subject) || 0) + 1)
    if (object) degree.set(object, (degree.get(object) || 0) + 1)
  })
  return Array.from(degree.entries())
    .sort((a, b) => b[1] - a[1])
    .map(([name]) => name)
})

const graphEntityAdjacency = computed(() => {
  const adjacency = new Map<string, Array<{ id: string; predicate: string }>>()
  const addEdge = (from: string, to: string, predicate: string) => {
    if (!from || !to || from === to) return
    const current = adjacency.get(from) || []
    if (!current.some((item) => item.id === to && item.predicate === predicate)) {
      current.push({ id: to, predicate })
      adjacency.set(from, current)
    }
  }

  graphPreviewData.value.triples.forEach((row) => {
    const predicate = String(row.predicate || '').trim().toUpperCase()
    if (!predicate || predicate === 'MENTIONS') return
    const subject = String(row.subject || '').trim()
    const object = String(row.object || '').trim()
    addEdge(subject, object, String(row.predicate || '').trim())
    addEdge(object, subject, String(row.predicate || '').trim())
  })

  return adjacency
})

const graphMentionsByEntity = computed(() => {
  const mapping = new Map<string, Array<{ chunkId: string; predicate: string }>>()
  graphPreviewData.value.triples.forEach((row) => {
    if (String(row.predicate || '').trim().toUpperCase() !== 'MENTIONS') return
    const subject = String(row.subject || '').trim()
    const chunkId = String(row.object || '').trim()
    if (!subject || !chunkId) return
    const current = mapping.get(subject) || []
    if (!current.some((item) => item.chunkId === chunkId)) {
      current.push({ chunkId, predicate: 'MENTIONS' })
      mapping.set(subject, current)
    }
  })
  return mapping
})

const graphStructure = computed(() => {
  const focus = String(graphFocusEntity.value || '').trim()
  if (!focus) return { nodes: [] as GraphNodeView[], links: [] as GraphLayoutLink[] }

  const nodes = new Map<string, GraphNodeView>()
  const links: GraphLayoutLink[] = []
  const firstOrder = graphEntityAdjacency.value.get(focus) || []
  const firstSelected = firstOrder.slice(0, Math.max(1, graphRelatedLimit.value))
  const firstIds = new Set(firstSelected.map((item) => item.id))
  const secondLimit = Math.max(2, Math.min(12, Math.ceil(graphRelatedLimit.value / 2)))
  const secondSelected: Array<{ sourceId: string; id: string; predicate: string }> = []
  const secondSeen = new Set<string>()

  nodes.set(focus, { id: focus, label: focus, type: 'center', x: 0, y: 0, order: 0 })

  firstSelected.forEach((item) => {
    nodes.set(item.id, { id: item.id, label: item.id, type: 'entity', x: 0, y: 0, order: 1 })
    links.push({ sourceId: focus, targetId: item.id, predicate: item.predicate })
  })

  firstSelected.forEach((item) => {
    const neighbors = graphEntityAdjacency.value.get(item.id) || []
    neighbors.forEach((neighbor) => {
      if (neighbor.id === focus || firstIds.has(neighbor.id) || secondSeen.has(neighbor.id)) return
      if (secondSelected.length >= secondLimit) return
      secondSeen.add(neighbor.id)
      secondSelected.push({ sourceId: item.id, id: neighbor.id, predicate: neighbor.predicate })
    })
  })

  secondSelected.forEach((item) => {
    nodes.set(item.id, { id: item.id, label: item.id, type: 'entity', x: 0, y: 0, order: 2 })
    links.push({ sourceId: item.sourceId, targetId: item.id, predicate: item.predicate })
  })

  const mentionSourceIds = [focus, ...firstSelected.map((item) => item.id)]
  const chunkSeen = new Set<string>()
  mentionSourceIds.forEach((entityId) => {
    const mentionRows = graphMentionsByEntity.value.get(entityId) || []
    mentionRows.forEach((row) => {
      if (chunkSeen.size >= Math.max(1, graphMentionLimit.value) || chunkSeen.has(row.chunkId)) return
      chunkSeen.add(row.chunkId)
      const meta = graphChunkLookup.value[row.chunkId]
      nodes.set(row.chunkId, {
        id: row.chunkId,
        label: `片段 ${chunkSeen.size}`,
        subtitle: '',
        contentPreview: meta?.content_preview || row.chunkId,
        type: 'chunk',
        x: 0,
        y: 0,
        order: 1,
      })
      links.push({ sourceId: entityId, targetId: row.chunkId, predicate: row.predicate })
    })
  })

  return { nodes: Array.from(nodes.values()), links }
})

const stopGraphSimulation = () => {
  if (graphD3Simulation) {
    graphD3Simulation.stop()
    graphD3Simulation = null
  }
}

const getD3NodeRadius = (node: GraphNodeView) => {
  if (node.type === 'center') return 42
  if (node.type === 'entity') return node.order === 2 ? 24 : 28
  return 18
}

const getD3NodeFill = (node: D3GraphNode) => {
  if (node.type === 'center') return '#f87171'
  if (node.type === 'entity') return '#f9a8d4'
  return '#93c5fd'
}

const getD3NodeStroke = (node: D3GraphNode) => {
  if (node.type === 'center') return '#ef4444'
  if (node.type === 'entity') return '#ec4899'
  return '#3b82f6'
}

const getD3NodeLabel = (node: D3GraphNode) => {
  const label = String(node.label || '')
  if (node.type === 'chunk') return label.length > 10 ? `${label.slice(0, 9)}…` : label
  return label.length > 12 ? `${label.slice(0, 11)}…` : label
}

const buildD3Nodes = (width: number, height: number): D3GraphNode[] => {
  const centerX = width / 2
  const centerY = height / 2
  const rawNodes = graphStructure.value.nodes

  const firstEntities = rawNodes.filter((node) => node.type === 'entity' && node.order === 1)
  const secondEntities = rawNodes.filter((node) => node.type === 'entity' && node.order === 2)
  const chunks = rawNodes.filter((node) => node.type === 'chunk')

  const getRingPosition = (index: number, total: number, radius: number, offset = -Math.PI / 2) => {
    const angle = (Math.PI * 2 * index) / Math.max(total, 1) + offset
    return {
      x: centerX + Math.cos(angle) * radius,
      y: centerY + Math.sin(angle) * radius,
    }
  }

  return rawNodes.map((node) => {
    let targetX = centerX
    let targetY = centerY

    if (node.type === 'center') {
      targetX = centerX
      targetY = centerY
    } else if (node.type === 'entity' && node.order === 1) {
      const index = firstEntities.findIndex((item) => item.id === node.id)
      const point = getRingPosition(index, firstEntities.length, 145)
      targetX = point.x
      targetY = point.y
    } else if (node.type === 'entity' && node.order === 2) {
      const index = secondEntities.findIndex((item) => item.id === node.id)
      const point = getRingPosition(index, secondEntities.length, 245, -Math.PI / 2 + 0.35)
      targetX = point.x
      targetY = point.y
    } else if (node.type === 'chunk') {
      const index = chunks.findIndex((item) => item.id === node.id)
      const point = getRingPosition(index, chunks.length, 225, -Math.PI / 2 + 0.75)
      targetX = point.x
      targetY = point.y
    }

    return {
      ...node,
      radius: getD3NodeRadius(node),
      targetX,
      targetY,
      x: targetX,
      y: targetY,
      fx: node.type === 'center' ? targetX : null,
      fy: node.type === 'center' ? targetY : null,
    }
  })
}

const renderD3Graph = async () => {
  if (!graphPreviewOpen.value || graphPreviewView.value !== 'graph') return

  await nextTick()

  const root = graphD3RootRef.value
  if (!root) return

  stopGraphSimulation()
  root.innerHTML = ''

  const width = root.clientWidth || 800
  const height = 560

  const nodes = buildD3Nodes(width, height)
  const links: D3GraphLink[] = graphStructure.value.links.map((link) => ({
    source: link.sourceId,
    target: link.targetId,
    predicate: link.predicate,
  }))

  if (!nodes.length) return

  const svg = d3
    .select(root)
    .append('svg')
    .attr('width', '100%')
    .attr('height', height)
    .attr('viewBox', `0 0 ${width} ${height}`)
    .style('font-family', 'Microsoft YaHei, sans-serif')
    .style('display', 'block')

  const viewport = svg.append('g')

  svg.call(
    d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.5, 2.5])
      .on('zoom', (event) => {
        viewport.attr('transform', event.transform.toString())
      }) as never,
  )

  const defs = svg.append('defs')
  const shadow = defs.append('filter').attr('id', 'kg-node-shadow')
  shadow
    .append('feDropShadow')
    .attr('dx', 0)
    .attr('dy', 6)
    .attr('stdDeviation', 6)
    .attr('flood-color', 'rgba(15, 23, 42, 0.16)')

  const link = viewport
    .append('g')
    .attr('stroke-linecap', 'round')
    .selectAll('line')
    .data(links)
    .join('line')
    .attr('stroke', '#cbd5e1')
    .attr('stroke-width', 2)
    .attr('opacity', 0.9)

  const linkLabel = viewport
    .append('g')
    .selectAll('text')
    .data(links)
    .join('text')
    .text((d) => d.predicate)
    .attr('font-size', 11)
    .attr('fill', '#64748b')
    .attr('text-anchor', 'middle')
    .attr('paint-order', 'stroke')
    .attr('stroke', '#ffffff')
    .attr('stroke-width', 3)
    .attr('stroke-linejoin', 'round')
    .attr('pointer-events', 'none')

  const node = viewport
    .append('g')
    .selectAll<SVGGElement, D3GraphNode>('g')
    .data(nodes)
    .join('g')
    .style('cursor', 'grab')
    .on('dblclick', (event, d) => {
      event.stopPropagation()
      if (d.type === 'chunk') {
        window.alert(d.contentPreview || d.label)
        return
      }
      promoteGraphCenter(d)
    })

  node
    .append('circle')
    .attr('r', (d) => d.radius)
    .attr('fill', (d) => getD3NodeFill(d))
    .attr('stroke', (d) => getD3NodeStroke(d))
    .attr('stroke-width', 2)
    .attr('filter', 'url(#kg-node-shadow)')

  node
    .append('text')
    .text((d) => getD3NodeLabel(d))
    .attr('y', (d) => d.radius + 16)
    .attr('text-anchor', 'middle')
    .attr('font-size', 12)
    .attr('fill', '#0f172a')
    .attr('pointer-events', 'none')

  node.append('title').text((d) => {
    if (d.type === 'chunk') return d.contentPreview || d.label
    if (d.type === 'center') return `中心实体：${d.label}`
    return `实体：${d.label}\n双击可切换为中心实体`
  })

  graphD3Simulation = d3
    .forceSimulation<D3GraphNode>(nodes)
    .force(
      'link',
      d3
        .forceLink<D3GraphNode, D3GraphLink>(links)
        .id((d) => d.id)
        .distance((d) => {
          const target = d.target as D3GraphNode
          return target.type === 'chunk' ? 160 : target.order === 2 ? 170 : 135
        })
        .strength(0.78),
    )
    .force(
      'charge',
      d3.forceManyBody<D3GraphNode>().strength((d) => {
        if (d.type === 'center') return -1200
        if (d.type === 'entity') return d.order === 2 ? -520 : -760
        return -360
      }),
    )
    .force(
      'collision',
      d3.forceCollide<D3GraphNode>().radius((d) => d.radius + 18),
    )
    .force(
      'x',
      d3.forceX<D3GraphNode>((d) => d.targetX).strength((d) => (d.type === 'center' ? 0.5 : 0.12)),
    )
    .force(
      'y',
      d3.forceY<D3GraphNode>((d) => d.targetY).strength((d) => (d.type === 'center' ? 0.5 : 0.12)),
    )
    .alpha(0.9)
    .alphaDecay(0.035)

  const dragBehavior = d3
    .drag<SVGGElement, D3GraphNode>()
    .on('start', (event, d) => {
      if (!event.active) graphD3Simulation?.alphaTarget(0.18).restart()
      d.fx = d.x
      d.fy = d.y
    })
    .on('drag', (event, d) => {
      d.fx = event.x
      d.fy = event.y
    })
    .on('end', (event, d) => {
      if (!event.active) graphD3Simulation?.alphaTarget(0.03)

      if (d.type === 'center') {
        d.fx = d.x
        d.fy = d.y
      } else {
        d.fx = null
        d.fy = null
      }
    })

  node.call(dragBehavior)

  graphD3Simulation.on('tick', () => {
    link
      .attr('x1', (d) => (d.source as D3GraphNode).x || 0)
      .attr('y1', (d) => (d.source as D3GraphNode).y || 0)
      .attr('x2', (d) => (d.target as D3GraphNode).x || 0)
      .attr('y2', (d) => (d.target as D3GraphNode).y || 0)

    linkLabel
      .attr('x', (d) => (((d.source as D3GraphNode).x || 0) + ((d.target as D3GraphNode).x || 0)) / 2)
      .attr('y', (d) => (((d.source as D3GraphNode).y || 0) + ((d.target as D3GraphNode).y || 0)) / 2 - 6)

    node.attr('transform', (d) => `translate(${d.x || 0}, ${d.y || 0})`)
  })
}

const promoteGraphCenter = (node: { id: string; type: 'center' | 'entity' | 'chunk' }) => {
  if (node.type === 'chunk') return
  if (graphFocusEntity.value === node.id) return
  graphFocusEntity.value = node.id
}



const resetMessages = () => {
  error.value = ''
  successMessage.value = ''
}

const loadCreateOptions = async () => {
  try {
    const options = await getKnowledgeBaseCreateOptions()
    if (options.vectorStoreTypes.length) {
      vectorStoreTypeOptions.value = options.vectorStoreTypes
      if (!vectorStoreTypeOptions.value.includes(createForm.vector_store_type)) {
        createForm.vector_store_type = vectorStoreTypeOptions.value[0]
      }
    }
    if (options.embedModels.length) {
      embedModelOptions.value = options.embedModels
      if (!embedModelOptions.value.includes(createForm.embed_model)) {
        createForm.embed_model = embedModelOptions.value[0]
      }
    }
  } catch {
    // keep defaults
  }
}

const downloadTriplesCsv = () => {
  if (!triplePreviewRows.value.length) return
  const headers = [
    '起点',
    '关系',
    '终点',
    '终点类型',
    '来源文件',
    '终点摘要',
    '权重',
    ...(graphPreviewShowInternalIds.value ? ['内部终点ID'] : []),
  ]
  const rows = triplePreviewRows.value.map((row) => [
    row.subject,
    row.predicate,
    row.object,
    row.objectType,
    row.sourceFile,
    row.objectSummary,
    String(row.weight),
    ...(graphPreviewShowInternalIds.value ? [row.internalObjectId || ''] : []),
  ])
  const csv = [headers, ...rows]
    .map((line) => line.map((cell) => `"${String(cell ?? '').replace(/"/g, '""')}"`).join(','))
    .join('\n')
  const blob = new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${selectedKnowledgeBase.value?.name || 'knowledge_base'}_图谱三元组.csv`
  link.click()
  URL.revokeObjectURL(url)
}

const stepNumber = <T extends Record<string, unknown>>(
  target: T,
  key: keyof T,
  step: number,
  min: number,
  max = Number.POSITIVE_INFINITY,
) => {
  const next = Math.min(max, Math.max(min, Number(target[key]) + step))
  target[key] = next as T[keyof T]
}

const loadKnowledgeBases = async () => {
  resetMessages()
  const data = await listKnowledgeBases()
  knowledgeBases.value = data
}

const loadKnowledgeBaseDetails = async () => {
  if (!selectedKnowledgeBase.value) return
  files.value = await listKnowledgeBaseFiles(selectedKnowledgeBase.value.name)
  kbInfoDraft.value = String(selectedKnowledgeBaseInfo.value?.kb_info || '')
  selectedFile.value = null
  pendingFiles.value = []
  qaPendingQuestionFile.value = null
  qaPendingAnswerFile.value = null
  editableDocs.value = []
  docsLoaded.value = false
  fileTable.page = 1
}

const submitCreateKnowledgeBase = async () => {
  resetMessages()
  try {
    await createKnowledgeBase({ ...createForm })
    successMessage.value = '\u77e5\u8bc6\u5e93\u5df2\u521b\u5efa\u3002'
    selectedMode.value = createForm.knowledge_base_name
    await loadKnowledgeBases()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u77e5\u8bc6\u5e93\u521b\u5efa\u5931\u8d25\u3002'
  }
}

const openFilePicker = () => fileInputRef.value?.click()

const openQaFilePicker = (role: 'question' | 'answer') => {
  if (role === 'question') {
    qaQuestionInputRef.value?.click()
    return
  }
  qaAnswerInputRef.value?.click()
}

const handleFileSelection = (event: Event) => {
  const input = event.target as HTMLInputElement
  pendingFiles.value = Array.from(input.files || [])
}

const handleQaFileSelection = (event: Event, role: 'question' | 'answer') => {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] || null
  if (role === 'question') {
    qaPendingQuestionFile.value = file
    return
  }
  qaPendingAnswerFile.value = file
}

const handleDropFiles = (event: DragEvent) => {
  pendingFiles.value = Array.from(event.dataTransfer?.files || [])
}

const uploadQaFile = async (role: 'question' | 'answer') => {
  if (!selectedKnowledgeBase.value) return
  const file = role === 'question' ? qaPendingQuestionFile.value : qaPendingAnswerFile.value
  if (!file) return
  resetMessages()
  try {
    await uploadQaKnowledgeBaseDoc({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      file_role: role,
      file,
      override: true,
    })
    await updateKnowledgeBaseInfo(selectedKnowledgeBase.value.name, kbInfoDraft.value)
    if (role === 'question') {
      qaPendingQuestionFile.value = null
      if (qaQuestionInputRef.value) qaQuestionInputRef.value.value = ''
    } else {
      qaPendingAnswerFile.value = null
      if (qaAnswerInputRef.value) qaAnswerInputRef.value.value = ''
    }
    if (graphForm.auto_build_graph) {
      await runBuildGraph()
    }
    successMessage.value = role === 'question' ? '问题文件已上传。' : '答案文件已上传。'
    await loadKnowledgeBaseDetails()
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'QA 文件上传失败。'
  }
}

const uploadSelectedFiles = async () => {
  if (!selectedKnowledgeBase.value || pendingFiles.value.length === 0) return
  resetMessages()
  try {
    await uploadKnowledgeBaseDocs({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      files: pendingFiles.value,
      override: true,
      to_vector_store: true,
      chunk_size: fileConfig.chunk_size,
      chunk_overlap: fileConfig.chunk_overlap,
      zh_title_enhance: fileConfig.zh_title_enhance,
    })
    await updateKnowledgeBaseInfo(selectedKnowledgeBase.value.name, kbInfoDraft.value)
    if (graphForm.auto_build_graph) {
      await runBuildGraph()
    }
    successMessage.value = '\u6587\u4ef6\u5df2\u6dfb\u52a0\u5230\u77e5\u8bc6\u5e93\u3002'
    pendingFiles.value = []
    if (fileInputRef.value) fileInputRef.value.value = ''
    await loadKnowledgeBaseDetails()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u6587\u4ef6\u4e0a\u4f20\u5931\u8d25\u3002'
  }
}

const runBuildGraph = async () => {
  if (!selectedKnowledgeBase.value) return
  resetMessages()
  try {
    const result = await buildKnowledgeGraph({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      neo4j_uri: graphForm.neo4j_uri,
      neo4j_user: graphForm.neo4j_user,
      neo4j_password: graphForm.neo4j_password,
      neo4j_database: graphForm.neo4j_database,
      graph_mode: selectedKnowledgeBaseType.value === 'qa_separated' ? 'medical_qa' : 'auto',
      split_mode: graphForm.split_mode,
      relation_extractor_mode: graphForm.relation_extractor_mode,
      graph_chunk_size: graphForm.graph_chunk_size,
      graph_chunk_overlap: graphForm.graph_chunk_overlap,
      min_unit_chars: graphForm.min_unit_chars,
      top_entities_per_chunk: graphForm.top_entities_per_chunk,
      min_cooccur: graphForm.min_cooccur,
      relation_window: graphForm.relation_window,
      enable_global_entity_pruning: selectedKnowledgeBaseType.value === 'qa_separated' ? false : true,
      max_entity_unit_coverage_ratio: selectedKnowledgeBaseType.value === 'qa_separated' ? 0.2 : 0.08,
      max_entity_unit_coverage_count: null,
      clear_existing: graphForm.clear_existing_graph,
      batch_size: graphForm.batch_size,
      max_source_chunks: graphForm.max_source_chunks || undefined,
      template_terms: graphForm.template_terms,
      stopwords: graphForm.stopwords,
      relation_confidence_threshold: graphForm.relation_confidence_threshold,
      answer_sentence_max_chars: graphForm.answer_sentence_max_chars,
      max_answers_per_question: graphForm.max_answers_per_question,
      relation_model_path: graphForm.relation_model_path || undefined,
      relation_schema_path: graphForm.relation_schema_path || undefined,
      cblue_root_path: graphForm.cblue_root_path || undefined,
      ner_model_path: graphForm.ner_model_path || undefined,
    })
    if (/failed|error/i.test(result)) {
      throw new Error(extractBackendErrorMessage(result, '\u56fe\u8c31\u6784\u5efa\u5931\u8d25\u3002'))
    }
    successMessage.value = '\u5df2\u89e6\u53d1\u6784\u5efa/\u66f4\u65b0\u56fe\u8c31\u7d22\u5f15\u3002'
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u56fe\u8c31\u6784\u5efa\u5931\u8d25\u3002'
  }
}

const loadGraphPreview = async () => {
  if (!selectedKnowledgeBase.value) return
  resetMessages()
  try {
    const ret = await previewKnowledgeGraph({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      neo4j_uri: graphForm.neo4j_uri,
      neo4j_user: graphForm.neo4j_user,
      neo4j_password: graphForm.neo4j_password,
      neo4j_database: graphForm.neo4j_database,
      chunk_limit: 50,
      entity_limit: 50,
      relation_limit: 100,
      triple_limit: 200,
    })
    const data = (ret.data || {}) as Partial<GraphPreviewData>
    graphPreviewData.value = {
      chunks_count: Number(data.chunks_count || 0),
      entities_count: Number(data.entities_count || 0),
      mentions_count: Number(data.mentions_count || 0),
      related_count: Number(data.related_count || 0),
      chunks: Array.isArray(data.chunks) ? data.chunks : [],
      entities: Array.isArray(data.entities) ? data.entities : [],
      mentions: Array.isArray(data.mentions) ? data.mentions : [],
      related: Array.isArray(data.related) ? data.related : [],
      triples: Array.isArray(data.triples) ? data.triples : [],
    }
    graphPreviewView.value = 'chunks'
    graphPreviewShowInternalIds.value = false
    graphRelatedLimit.value = 8
    graphMentionLimit.value = 10
    graphFocusEntity.value = graphFocusEntities.value[0] || ''
    graphPreviewOpen.value = true
    successMessage.value = `\u56fe\u8c31\u9884\u89c8\u5df2\u5237\u65b0\uff1a\u6587\u672c\u5757 ${graphPreviewData.value.chunks_count}\uff0c\u5b9e\u4f53 ${graphPreviewData.value.entities_count}\uff0c\u4e09\u5143\u7ec4 ${graphPreviewData.value.triples.length}`
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u56fe\u8c31\u9884\u89c8\u5931\u8d25\u3002'
  }
}

const selectFile = (file: KnowledgeBaseFileItem) => {
  selectedFile.value = file
}

const openFileDocs = async (file: KnowledgeBaseFileItem) => {
  if (!selectedKnowledgeBase.value || !file.file_name) return

  resetMessages()
  selectedFile.value = file

  try {
    const docs = await searchKnowledgeBaseDocs({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      file_name: file.file_name,
    })

    editableDocs.value = docs.map((doc) => ({
      ...doc,
      to_del: '',
    }))

    docsLoaded.value = true
    docTable.page = 1
    editingDocContentKey.value = ''

    await nextTick()
    docsSectionRef.value?.scrollIntoView({ behavior: 'auto', block: 'nearest' })
  } catch (err) {
    error.value = err instanceof Error ? err.message : '读取文件内文档失败。'
  }
}

const downloadSelectedFile = () => {
  if (!selectedKnowledgeBase.value || !selectedFile.value?.file_name) return
  window.open(
    getKnowledgeBaseDownloadUrl(selectedKnowledgeBase.value.name, selectedFile.value.file_name),
    '_blank',
  )
}

const updateSelectedDocs = async () => {
  if (!selectedKnowledgeBase.value || !selectedFile.value?.file_name) return

  const fileName = selectedFile.value.file_name
  const wasInDb = Boolean(selectedFile.value.in_db)

  resetMessages()

  try {
    await updateKnowledgeBaseDocs({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      file_names: [fileName],
      chunk_size: fileConfig.chunk_size,
      chunk_overlap: fileConfig.chunk_overlap,
      zh_title_enhance: fileConfig.zh_title_enhance,
    })

    successMessage.value = wasInDb
      ? '已将文件重新添加至向量库。'
      : '已将文件添加至向量库。'

    await loadKnowledgeBaseDetails()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '更新向量库失败。'
  }
}

const deleteSelectedDocs = async (deleteContent: boolean) => {
  if (!selectedKnowledgeBase.value || !selectedFile.value?.file_name) return
  resetMessages()
  try {
    await deleteKnowledgeBaseDocs({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      file_names: [selectedFile.value.file_name],
      delete_content: deleteContent,
    })
    successMessage.value = deleteContent
      ? '\u5df2\u4ece\u77e5\u8bc6\u5e93\u4e2d\u5220\u9664\u6587\u4ef6\u3002'
      : '\u5df2\u4ece\u5411\u91cf\u5e93\u5220\u9664\u6587\u4ef6\u3002'
    await loadKnowledgeBaseDetails()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u5220\u9664\u6587\u4ef6\u5931\u8d25\u3002'
  }
}

const runRecreateVectorStore = async () => {
  if (!selectedKnowledgeBase.value) return
  resetMessages()
  try {
    if (selectedKnowledgeBaseType.value === 'qa_separated') {
      const result = await recreateQaKnowledgeBaseVectorStore({
        knowledge_base_name: selectedKnowledgeBase.value.name,
        not_refresh_vs_cache: false,
      })
      if (Number(result.code || 200) !== 200) {
        throw new Error(String(result.msg || '\u91cd\u5efa QA \u5411\u91cf\u5e93\u5931\u8d25\u3002'))
      }
    } else {
      const result = await recreateKnowledgeBaseVectorStore({
        knowledge_base_name: selectedKnowledgeBase.value.name,
        allow_empty_kb: true,
        vs_type: String(selectedKnowledgeBaseInfo.value?.vs_type || 'faiss'),
        embed_model: String(selectedKnowledgeBaseInfo.value?.embed_model || createForm.embed_model),
        chunk_size: fileConfig.chunk_size,
        chunk_overlap: fileConfig.chunk_overlap,
        zh_title_enhance: fileConfig.zh_title_enhance,
      })
      if (/failed|error/i.test(result)) {
        throw new Error(extractBackendErrorMessage(result, '\u91cd\u5efa\u5411\u91cf\u5e93\u5931\u8d25\u3002'))
      }
    }
    successMessage.value = '\u5df2\u89e6\u53d1\u4f9d\u636e\u6e90\u6587\u4ef6\u91cd\u5efa\u5411\u91cf\u5e93\u3002'
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u91cd\u5efa\u5411\u91cf\u5e93\u5931\u8d25\u3002'
  }
}

const saveDocChanges = async () => {
  editingDocContentKey.value = ''
  if (!selectedKnowledgeBase.value || !selectedFile.value?.file_name) return
  resetMessages()
  try {
    const nextDocs = editableDocs.value
      .filter((doc) => !['Y', 'y', '1'].includes(String(doc.to_del || '').trim()))
      .map((doc) => ({
        page_content: doc.page_content,
        type: doc.type || 'Document',
        metadata: doc.metadata || {},
      }))

    await updateKnowledgeBaseDocs({
      knowledge_base_name: selectedKnowledgeBase.value.name,
      file_names: [selectedFile.value.file_name],
      docs: {
        [selectedFile.value.file_name]: nextDocs,
      },
      override_custom_docs: true,
      chunk_size: fileConfig.chunk_size,
      chunk_overlap: fileConfig.chunk_overlap,
      zh_title_enhance: fileConfig.zh_title_enhance,
    })
    successMessage.value = '\u6587\u4ef6\u5185\u6587\u6863\u66f4\u6539\u5df2\u4fdd\u5b58\u3002'
    await openFileDocs(selectedFile.value)
    await loadKnowledgeBaseDetails()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u4fdd\u5b58\u66f4\u6539\u5931\u8d25\u3002'
  }
}

const removeKnowledgeBase = async (kbName: string) => {
  resetMessages()
  try {
    await deleteKnowledgeBase(kbName)
    successMessage.value = `\u77e5\u8bc6\u5e93 ${kbName} \u5df2\u5220\u9664\u3002`
    selectedMode.value = ''
    files.value = []
    selectedFile.value = null
    editableDocs.value = []
    await loadKnowledgeBases()
  } catch (err) {
    error.value = err instanceof Error ? err.message : '\u5220\u9664\u77e5\u8bc6\u5e93\u5931\u8d25\u3002'
  }
}

watch(selectedMode, async (value) => {
  if (!value || value === '__create__') return
  await loadKnowledgeBaseDetails()
})

watch([error, successMessage], () => {
  if (toastTimer.value !== null) {
    window.clearTimeout(toastTimer.value)
    toastTimer.value = null
  }
  if (!error.value && !successMessage.value) return
  toastTimer.value = window.setTimeout(() => {
    error.value = ''
    successMessage.value = ''
    toastTimer.value = null
  }, 3600)
})

watch(
  () => fileTable.pageSize,
  () => {
    fileTable.page = 1
  },
)

watch(
  () => docTable.pageSize,
  () => {
    docTable.page = 1
  },
)

watch(
  graphStructure,
  () => {
    if (!graphPreviewOpen.value || graphPreviewView.value !== 'graph') return
    void renderD3Graph()
  },
  { deep: true },
)

watch(
  graphFocusEntities,
  (entities) => {
    if (!entities.length) {
        graphFocusEntity.value = ''
        stopGraphSimulation()
        return
    }

    if (!entities.includes(graphFocusEntity.value)) {
      graphFocusEntity.value = entities[0]
    }
  },
  { immediate: true },
)

watch(graphPreviewOpen, async (open) => {
  if (!open) {
    stopGraphSimulation()
    return
  }

  if (graphPreviewView.value === 'graph') {
    await nextTick()
    await renderD3Graph()
  }
})

watch(graphPreviewView, async (view) => {
  if (view !== 'graph' || !graphPreviewOpen.value) {
    stopGraphSimulation()
    return
  }

  await nextTick()
  graphPreviewNavRef.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  await renderD3Graph()
})

onBeforeUnmount(() => {
  stopGraphSimulation()
  if (toastTimer.value !== null) {
    window.clearTimeout(toastTimer.value)
  }
})

void (async () => {
  await loadKnowledgeBases()
  await loadCreateOptions()
  try {
    const recommendation = await getKnowledgeGraphRecommendation()
    const data = recommendation.data || {}
    graphForm.split_mode = (data.split_mode as 'window' | 'sentence') || graphForm.split_mode
    graphForm.graph_chunk_size = Number(data.graph_chunk_size || graphForm.graph_chunk_size)
    graphForm.graph_chunk_overlap = Number(data.graph_chunk_overlap || graphForm.graph_chunk_overlap)
    graphForm.min_unit_chars = Number(data.min_unit_chars || graphForm.min_unit_chars)
    graphForm.top_entities_per_chunk = Number(data.top_entities_per_chunk || graphForm.top_entities_per_chunk)
    graphForm.min_cooccur = Number(data.min_cooccur || graphForm.min_cooccur)
    graphForm.relation_window = Number(data.relation_window || graphForm.relation_window)
    graphForm.template_terms = Array.isArray(data.template_terms)
      ? data.template_terms.join(', ')
      : graphForm.template_terms
    graphForm.stopwords = Array.isArray(data.stopwords)
      ? data.stopwords.join(', ')
      : graphForm.stopwords
  } catch {
    // keep defaults
  }
})()
</script>

<style scoped>
.toast-fade-enter-active,
.toast-fade-leave-active {
  transition: opacity 0.25s ease, transform 0.25s ease;
}

.toast-fade-enter-from,
.toast-fade-leave-to {
  opacity: 0;
  transform: translateY(-10px);
}
.kb-file-table-scroll {
  scrollbar-width: thin;
  scrollbar-color: #94a3b8 #e2e8f0;
  scrollbar-gutter: stable both-edges;
}

.kb-file-table-scroll::-webkit-scrollbar {
  width: 12px;
  height: 12px;
  display: block;
}

.kb-file-table-scroll::-webkit-scrollbar-track {
  background: #e2e8f0;
  border-radius: 999px;
}

.kb-file-table-scroll::-webkit-scrollbar-thumb {
  background: #94a3b8;
  border-radius: 999px;
  border: 2px solid #e2e8f0;
}

.kb-file-table-scroll::-webkit-scrollbar-thumb:hover {
  background: #64748b;
}
</style>
