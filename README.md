# MedRAG-Insight

基于 `Langchain-Chatchat` 二次开发的医疗场景 RAG 项目，当前仓库以 `chatchat-server` 为核心，重点覆盖医学知识库检索、图谱增强检索、个性化 RAG 以及相关服务端能力。

## 项目定位

`MedRAG-Insight` 面向毕设展示与后续迭代，保留了上游项目的通用 RAG/Agent 基础能力，并在此基础上加入了更贴近医疗问答与医学知识组织的服务端改造。

## 当前仓库包含

- 服务端源码：`chatchat/`、`langchain_chatchat/`、`langchain_chatRAG/`
- 部署与脚本：`deploy/`、`scripts/`
- 文档与测试：`docs/`、`tests/`
- 项目配置：`pyproject.toml`、`poetry.lock`、各类 `*.yaml`

## 当前仓库不包含

以下内容默认不会上传到 GitHub：

- 本地环境与缓存：`.env`、`.venv/`、`node_modules/`、`__pycache__/`
- 日志与临时文件：`data/logs/`、`tmp/`、`_codex_review_tmp/`
- 本地知识库数据：`data/knowledge_base/` 下的数据库、向量索引、测试知识库
- 本地模型与权重：`models/` 下的大模型、checkpoint、`*.bin`、`*.safetensors`、`*.onnx`

这意味着克隆仓库后，需要你自己准备模型文件、知识库原始数据和运行环境。

## 快速开始

1. 创建并激活 Python 虚拟环境
2. 安装依赖
3. 按需修改 `basic_settings.yaml`、`model_settings.yaml`、`kb_settings.yaml`
4. 准备本地模型与知识库数据
5. 启动服务端

示例：

```powershell
poetry install
```

## 说明

- 当前仓库名建议使用：`MedRAG-Insight`
- 当前仓库根目录建议使用：`F:\biyesheji\yuanma\Langchain-Chatchat\libs\chatchat-server`
- 若需公开展示，建议在论文或仓库说明中明确标注：本项目基于 `Langchain-Chatchat` 二次开发

## Acknowledgement

This project is built on top of [Langchain-Chatchat](https://github.com/chatchat-space/Langchain-Chatchat). The upstream project provides the foundational RAG and Agent framework used by this repository.
