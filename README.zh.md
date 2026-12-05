# Hugging Face Skills

[ [English](README.md) | **中文** ]

Hugging Face Skills 是针对数据集创建、模型训练与评测等 AI/ML 任务的行为定义集合。各大客户端插件市场默认将 `hf-cli` 技能作为核心 Hub 操作的引导入口；其余工作流技能可通过 `hf skills add <skill-name>` 按需安装，也可由支持技能机制的客户端通过 CLI/MCP 集成自动发现。

本仓库中的所有技能均遵循标准化的 [Agent Skills](https://agentskills.io/home) 格式规范。

> [!NOTE]
> **只想让您的智能体快速访问 Hugging Face Hub？** 建议从 [`hf-cli`](https://huggingface.co/docs/hub/agents-cli) 起步。它是官方推荐的首选安装技能：能够教会智能体使用全套 `hf` 命令（检索模型、管理数据集与存储桶 Bucket、启动 Spaces、运行作业 Jobs 等），并且直接基于本地安装的 CLI 自动生成，确保始终与最新版本保持同步。

## 技能如何工作？(How do Skills work?)

在实际使用中，技能（Skills）是以独立文件夹形式打包的指令、脚本与资源集合，供 AI 智能体在特定应用场景下调用。每个技能文件夹均包含一个带有 YAML 前置元数据（名称 `name` 与描述 `description`）的 `SKILL.md` 文件，随后是编程智能体在技能激活期间严格遵循的操作指南。

> [!TIP]
> 如果当前使用的智能体尚不支持 Skills 规范，可直接将 [`agentsmd/AGENTS.md`](agentsmd/AGENTS.md) 作为备选回退方案。

本仓库中的 `hf-cli` 技能还可通过以下渠道获取：
 - Cursor 插件市场（https://cursor.com/marketplace/huggingface）
 - Codex 插件目录（https://developers.openai.com/codex/plugins）

## 安装指南 (Installation)

Hugging Face Skills 全面兼容 Claude Code、Codex、Gemini CLI 与 Cursor。

### Claude Code

1. 将本仓库注册为插件市场：

```
/plugin marketplace add huggingface/skills
```

2. 安装 CLI 核心技能：

```
/plugin install hf-cli@huggingface/skills
```

3. 如需安装其他 Hugging Face 技能，请使用 `hf` CLI：

```
hf skills add <skill-name>
```

### Codex

1. 将本仓库 `skills/` 目录中所需的技能复制或软链接至 Codex 的标准 `.agents/skills` 目录之一（例如 `$REPO_ROOT/.agents/skills` 或 `$HOME/.agents/skills`），具体请参阅 [Codex Skills 官方指南](https://developers.openai.com/codex/skills/)。

2. 当技能就位后，Codex 将依据 Agent Skills 标准自动发现它，并在决定使用或被显式调用时加载 `SKILL.md` 中的指令。

3. 如果当前 Codex 环境仍依赖 `AGENTS.md`，可直接采用本仓库中生成的 [`agentsmd/AGENTS.md`](agentsmd/AGENTS.md) 文件作为整合指令回退方案。

### Gemini CLI

1. 本仓库内置 `gemini-extension.json`，用于与 Gemini CLI 无缝集成。

2. 本地安装：

```
gemini extensions install . --consent
```

或直接通过 GitHub 仓库地址安装：

```
gemini extensions install https://github.com/huggingface/skills.git --consent
```

4. 更多详情请参阅 [Gemini CLI 扩展文档](https://geminicli.com/docs/extensions/#installing-an-extension)。

### Cursor

本仓库包含 Cursor 插件清单文件：

- `.cursor-plugin/plugin.json`
- `.mcp.json`（已预配置 Hugging Face MCP 服务器地址）

可通过 Cursor 插件安装流程填入仓库 URL（或本地检出路径）完成安装。插件市场入口有意仅限定暴露 `hf-cli`；其余工作流技能请通过 `hf skills add <skill-name>` 安装。

对于仓库贡献者，可使用以下命令重新生成清单：

```bash
./scripts/publish.sh
```

## 技能列表 (Skills)

本仓库已内置多款即用型技能，同时也欢迎向本仓库贡献全新技能。

### 可用技能 (Available skills)

| 名称 (Name) | 描述 (Description) | 文档 (Documentation) |
|------|-------------|---------------|
| `hf-cli` | Hugging Face Hub CLI (`hf`)，用于在 Hugging Face Hub 上下载、上传及管理模型、数据集、Spaces、存储桶、仓库、论文、计算作业等资源。 | [SKILL.md](skills/hf-cli/SKILL.md) |
| `hf-cloud-aws-context-discovery` | 在启动任何 AWS 任务前，自动探测用户本地 AWS 上下文环境（当前激活 Profile、区域 Region、账号 ID 及调用方身份）。 | [SKILL.md](skills/hf-cloud-aws-context-discovery/SKILL.md) |
| `hf-cloud-python-env-setup` | 为 SageMaker / AWS 开发配置隔离的 Python 运行环境，精准匹配 Python 版本与最新 boto3 依赖。 | [SKILL.md](skills/hf-cloud-python-env-setup/SKILL.md) |
| `hf-cloud-sagemaker-deployment-planner` | 规划并协调将模型部署至 Amazon SageMaker AI 的全流程。 | [SKILL.md](skills/hf-cloud-sagemaker-deployment-planner/SKILL.md) |
| `hf-cloud-sagemaker-iam-preflight` | 在执行模型部署或训练前，预检并确保存在可用的 SageMaker 执行角色（IAM Role）。 | [SKILL.md](skills/hf-cloud-sagemaker-iam-preflight/SKILL.md) |
| `hf-cloud-sagemaker-production-defaults` | 创建默认开启自动扩缩容、CloudWatch 告警与资源标签的 SageMaker 推理端点（实时、缩容至零或异步模式）。 | [SKILL.md](skills/hf-cloud-sagemaker-production-defaults/SKILL.md) |
| `hf-cloud-serving-image-selection` | 为 SageMaker 模型部署甄选最适配的推理容器，并检索其当前最新的镜像 URI。 | [SKILL.md](skills/hf-cloud-serving-image-selection/SKILL.md) |
| `hf-mem` | 无需实际下载模型，即可精准估算运行 Hugging Face 模型所需的 GPU 显存（模型权重、KV 缓存与推理开销）并判断是否适配指定 GPU。 | [SKILL.md](skills/hf-mem/SKILL.md) |
| `huggingface-best` | 当用户询问特定任务下的最佳、热门或推荐模型、选型建议，或基于基准评测分数对比模型时调用。 | [SKILL.md](skills/huggingface-best/SKILL.md) |
| `huggingface-datasets` | 面向 Hugging Face Dataset Viewer API 工作流：获取子集/划分元数据、分页浏览数据行、全文检索、条件过滤、下载 Parquet 链接及查看规模统计。 | [SKILL.md](skills/huggingface-datasets/SKILL.md) |
| `huggingface-gradio` | 使用 Python 构建 Gradio Web UI 界面与交互演示。 | [SKILL.md](skills/huggingface-gradio/SKILL.md) |
| `huggingface-lora-space-builder` | 针对用户提供的 LoRA 权重，在 Hugging Face Spaces 上构建并发布 Gradio 演示应用。 | [SKILL.md](skills/huggingface-lora-space-builder/SKILL.md) |
| `huggingface-papers` | 以 Markdown 格式检索和阅读 Hugging Face 论文页面，并通过 Papers API 获取作者、关联模型/数据集/Spaces、GitHub 仓库及项目主页等结构化元数据。 | [SKILL.md](skills/huggingface-papers/SKILL.md) |
| `huggingface-spaces` | 在 Hugging Face Spaces 上构建、部署并运维应用 —— 涵盖 Gradio / Docker / Static SDK、ZeroGPU 与独占硬件、模型加载、调试排错、存储桶、推理服务商与社区资助。 | [SKILL.md](skills/huggingface-spaces/SKILL.md) |
| `huggingface-trackio` | 使用 Trackio 追踪并可视化机器学习训练实验过程。 | [SKILL.md](skills/huggingface-trackio/SKILL.md) |
| `huggingface-vision-trainer` | 在 Hugging Face Jobs 云端 GPU 上，基于 Hugging Face Transformers 训练和微调目标检测（D-FINE、RT-DETR v2、DETR、YOLOS）、图像分类（timm 模型如 MobileNetV3、MobileViT、ResNet、ViT/DINOv3 及任意 Transformers 分类器）以及 SAM/SAM2 分割视觉模型。 | [SKILL.md](skills/huggingface-vision-trainer/SKILL.md) |
| `huggingface-zerogpu` | 基于 Gradio Spaces 与 Hugging Face Spaces ZeroGPU 打造 AI 演示与弹性 GPU 计算。 | [SKILL.md](skills/huggingface-zerogpu/SKILL.md) |
| `train-sentence-transformers` | 训练或微调 Sentence-Transformers 模型，涵盖 `SentenceTransformer`（双编码器，稠密或静态向量嵌入，用于检索、相似度、聚类、分类、复述挖掘、去重与多模态）、`CrossEncoder`（重排序器）与 `SparseEncoder`（SPLADE 稀疏向量编码器）。 | [SKILL.md](skills/train-sentence-transformers/SKILL.md) |
| `transformers-js` | 使用 Transformers.js 直接在 JavaScript/TypeScript 环境中运行前沿机器学习模型。 | [SKILL.md](skills/transformers-js/SKILL.md) |
| `trl-training` | 使用 TRL（Transformers Reinforcement Learning）训练与微调 Transformer 大语言模型。 | [SKILL.md](skills/trl-training/SKILL.md) |

### 在编程智能体中使用技能 (Using skills in your coding agent)

安装好技能后，只需在向编程智能体下达指令时直接提及对应技能即可：

- "Use the `hf-mem` skill to estimate the GPU memory needed for a 70B model run."
- "Use the `trl-training` skill to write an SFT training script for Qwen2.5."
- "Use the `huggingface-datasets` skill to inspect splits and sample rows from a dataset."
- "Use the `huggingface-papers` skill to read an arXiv paper and find its linked models."

编程智能体将在执行任务过程中自动加载相应的 `SKILL.md` 指导手册与辅助脚本。

### 贡献或定制技能 (Contribute or customize a skill)

1. 复制任意现有技能文件夹（例如 `hf-datasets/`）并重命名。
2. 更新新文件夹中 `SKILL.md` 的 YAML 前置元数据：
   ```markdown
   ---
   name: my-skill-name
   description: Describe what the skill does and when to use it
   ---

   # Skill Title
   Guidance + examples + guardrails
   ```
3. 添加或编辑指令所引用的辅助脚本、模板及配套文档。
4. 默认情况下不要将新技能添加至 `.claude-plugin/marketplace.json`。客户端市场有意限定仅收录 `hf-cli`；完整的 Hub CLI 市场清单会自动生成在 `.claude-plugin/marketplace-internal.json` 中。
5. 运行以下命令：
   ```bash
   ./scripts/publish.sh
   ```
   以重新生成并校验所有自动生成的元数据。
6. 在编程智能体中重新安装或重载技能包，使更新后的技能文件夹生效。

### 插件市场机制 (Marketplace)

`.claude-plugin/marketplace.json` 与 `.cursor-plugin/marketplace.json` 文件有意仅为客户端市场安装暴露 `hf-cli`。这样可以使安装时清单聚焦于核心 Hub 操作，并引导用户通过 `hf skills add <skill-name>` 按需获取本仓库中的其余技能。

自动生成的 `.claude-plugin/marketplace-internal.json` 文件包含完整的技能列表。发布自动化流水线会将其上传至 Hub 存储桶作为 `marketplace.json`，从而确保 `hf skills list`、`hf skills add` 与 `hf skills update` 始终能够发现所有可用技能。

支持技能机制的新一代集成还可以动态拉取能力。Hugging Face 的服务发现流支持客户端检索技能、MCP 服务器与 Spaces，同时 Skills-over-MCP 规范也正在推动通过 MCP 资源发现和消费技能的标准化进程。

### 更多参考资料 (Additional references)
- 直接在 [huggingface/skills](https://github.com/huggingface/skills) 浏览最新的指令、脚本与模板。
- 查阅各技能内部所引用的 Hugging Face 具体库或工作流的官方文档。

---

> **社区翻译免责声明**：本文档为开源社区提供的中文翻译版，仅供参考与学习交流。如翻译内容与英文原文存在出入，请以原版英文 [README.md](README.md) 为准。
