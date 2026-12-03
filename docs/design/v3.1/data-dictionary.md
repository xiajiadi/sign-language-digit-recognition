# v3.1 数据词典与迁移

schema 以 JSON Schema Draft 2020-12 定义类型、必填列和值域。CSV 每张表列名及顺序与 schema 一致，空值转 JSON null 并由字段的可空性判定。明确未知的枚举填 U 或 unknown；这不等同审批通过。合成或空模板可以运行，0 行校验通过仅指格式可用。真实台账在受控区。

## 概念、关系与主键

| 实体或关联表 | 键、约束与部署 |
|---|---|
| participant_registry | PK signer_id。独立验证成人才可参与工程用数据。evidence_ref 为受控登记引用，真实姓名、签字和身份映射留独立库。 |
| capture_registry | PK capture_id，FK signer_id。一次会次归属一名实际参与者，可带摄影者 collector_id。 |
| consent_ledger | PK consent_id，FK signer_id；UNIQUE(signer_id,purpose,effective_on)。历史状态追加新事件，保留以往生效记录，便于重现冻结时的核验。不同用途不复用许可。 |
| sample_manifest | PK sample_id；admitted 时 signer_id、capture_id、sha256、metadata 审核与来源必需。parent_sample_id 可空自引用，仅派生需要。source_segment_id 若存在须归属于直接父 clip。consent_ref 是当前 train 记录的引用。 |
| segment_manifest | PK segment_id，FK sample_id→clip。时间半开区间 [t0,t1)，上界为受控媒介时长，入库阶段核对。复核通过时两个独立标注者。未发生数字的区间不填 digit/variant。 |
| action_labels | PK label_id。UNIQUE(spec_ver,digit,variant)。项目候选 0、9 仅A，其余A/B，按项目规范用专家复核调整，不改历史版本。 |
| annotation_log | PK annotation_id，FK sample_id，可空 segment_id、label_id。一个样本的静态域或每个指定区间至多一个生效 approved 记录。修订将旧记录转为历史或另立新版本；完整历史的生产存储后续实现。 |
| dataset_registry／split_manifest | PK dataset_id。版本条目联合 PK(dataset_id,sample_id)，两个 FK 分别到数据集版本和媒体。记录真实 signer_id、dup_group、资产哈希及冻结当日 train_consent_id。任一参与者、重复哈希或重复簇在同版本不得跨 split。 |
| model_registry | PK model_id，FK dataset_id。正式模型引用冻结数据集与代码/包哈希、处理与阈值及标签映射。gate、classifier 和 package 各有角色版本。 |

### 教学逻辑模型

| 实体 | 字段及约束 | 默认存放 |
|---|---|---|
| 学习会话 | session_id PK；started_mono_ms、status、retention_mode；允许零个尝试。 | 会话内存，无学生实名。状态如 active/paused/ended。 |
| 学习任务 | task_id PK，revision 固定；task_type、target_digit（0..10）、prompt_asset。 | 题库。现有尝试保存题库版本引用。 |
| 练习尝试 | attempt_id PK，session_id/task_id FK，UNIQUE(session_id, seq)。math_result、sign_result 可空；可选 confirmed_model_id。 | 内存。非摄像 model_id 可空。数学和手语、机判分别写，0 与 null 不混淆。 |
| 识别事件 | PK(session_id,event_id)，attempt_id FK，model_id 只读模型包引用。含 key、时间、seq 等 I03 字段。 | 瞬态，关摄像、暂停、切题、换包或退出使旧窗口事件失效。通常不落盘。 |
| 教师复核 | review_id PK，attempt_id FK，criterion math/sign、decision、reason 可选、revision。 | 同一尝试可零至多条复核，最新只投影对应结果。 |
| 提交回执 | UNIQUE(attempt_id, operation, nonce)；保留请求指纹及结果。 | 默认会话缓存，避免重复写和冲突写。 |

课堂、题库、内存回执与训练存储分开。只有公开的软件包 model_id 可作为跨域追溯键。进一步持久化教学摘要须证明最小必要、明确角色范围、保留期限和对应许可。

## 旧表到新表

| 原字段 | 候选映射及依据 |
|---|---|
| sample_id, relative_path | 原临时 ID 可另做受控比对，参考迁移用相对 URI 的摘要稳定生成 staging ID；拒绝绝对路径、上跳和不安全字符。 |
| label | 只供受控人工核对。保留旧表，不自动写 digit、variant 或认定审核。 |
| collector_id | 旧号可能指采集者也可能指上传人。人工核证后填 collector_id；参与者由身份库另给 signer_id。 |
| session_id | 先确认是采集会次再填 capture_id；不赋作课堂 session_id。 |
| source, standard_ref, notes | 限制查阅旧值。专业人员确认后填 source_type、来源定位 source_ref 和独立 spec_ver，必要时过滤备注中的身份信息。 |
| public_consent | 仅提示找原件。不得自动建立 capture/train/public_display/public_distribution/model_release/child_pilot 任一许可。 |

迁移脚本仅写新的隔离清单，原文件保留。全目录结构可疑或同一文件不同标签时先核来源。把采集时间和独立采集会次、脸部/背景复查、变体、左右手及授权编号补齐，再批准。先按人分 train/dev/test，再仅增强 train，派生帧和其父项必须同分区。没有真实参与者映射时正式三分区停止。

## 字段清单（来自机器 Schema）

### participant_registry

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| signer_id | string | 实际表达手语者的匿名项目编号，身份库发放 |
| age_band | adult, under14, minor14to17, unknown | 仅成年人资格或适用未成年人年段，授权员核证 |
| identity_state | verified, unknown | 身份映射核验状态 |
| evidence_ref | string / null | 受控证据编号，不抄录身份信息 |

### capture_registry

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| capture_id | string | 研发采集会次，非课堂会话 |
| signer_id | string | 实际表达手语者的匿名项目编号，身份库发放 |
| collector_id | string / null | 摄影/采录操作员，允许未知或未登记 |
| captured_on | date | 实际采集自然日，由台账核实 |

### sample_manifest

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| sample_id | string | 物理资产或衍生资产随机唯一编号 |
| signer_id | string / null | 实际表达手语者的匿名项目编号，身份库发放 |
| capture_id | string / null | 研发采集会次，非课堂会话 |
| media_type | still, clip, unknown | 图像、短片或未知，解码后确认 |
| uri | string | 受控路径下的相对 URI；不得包含跳目录和外部路径 |
| sha256 | string / null | 媒体字节的 SHA-256 |
| parent_sample_id | string / null | 直接父样本；原始样本为空 |
| digit | integer / null | 项目数字语义；仅确认目标或待定标签字段，负例可空 |
| variant | A, B / null | 同一数字的项目动作实现 A/B；未定为空 |
| hand | L, R, U | 参与者实际左右手；未知 U，镜像是处理属性 |
| palm | in, out, back, U | 采录观察的掌向，未知 U |
| orientation | upright, horizontal, oblique, U | 采录的手指伸展或构形朝向 |
| lighting | normal, dim, backlit, U | 需要时从采录信息或人工审核取得 |
| background | plain, busy, U | 信息量粗分类，避免身份描述 |
| distance_cm | integer / null | 有记录才填厘米 |
| angle | frontal, oblique, U | 观测角度粗分类 |
| device | string / null | 去标识设备引用，避免公开序列号 |
| qc_status | accepted, hold, rejected | 媒体质量审核（与标注审查独立） |
| consent_ref | string / null | 当前训练授权记录，不能用于推定其他目的 |
| review_state | pending, approved, rejected | 标注、标签或区间的复核状态，按所处表解释 |
| spec_ver | 3.1 / null | 项目规范版本，独立于规范文献出版号 |
| dup_group | string / null | 复核后的近重复分组编号，未知为空 |
| remarks | string / null | 经最小化的受控说明、媒介变换方法或核验备注 |
| collector_id | string / null | 摄影/采录操作员，允许未知或未登记 |
| source_type | original, derived, unknown | 原始/派生/未知来源 |
| sample_kind | target, negative, transition, unknown | 目标、负例、过渡、未知；视频细分见区间 |
| source_ref | string / null | 原媒体或文献出处、动作示范页/词条引用，保留范围审查 |
| storage | controlled, quarantine | 动作数据的受控区或隔离区 |
| exif_status | clean, detected, unknown | 容器元数据风险清理及复查状态，含 XMP 和副帧检查 |
| privacy_review | clean, detected, unknown | 人工画面和内容隐私复查，有风险不得登记为 clean |
| source_segment_id | string / null | 抽帧或片段对应的直接父 clip 区间 |

### consent_ledger

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| consent_id | string | 单一用途下某次授权记录 ID |
| signer_id | string | 实际表达手语者的匿名项目编号，身份库发放 |
| age_band | adult, under14, minor14to17, unknown | 仅成年人资格或适用未成年人年段，授权员核证 |
| authorized_by | self, guardian, unknown | 主体本人/监护人，须有原件证据 |
| purpose | capture, train, child_pilot, public_display, public_distribution, model_release | 独立授权用途 |
| scope | string / null | 已说明的方式、范围、受众与渠道 |
| consent_doc_ref | string / null | 受限存放的同意证据引用 |
| policy_ver | string / null | 告知和保留政策版本 |
| verified_on | date / null | 管理员核实的日期 |
| verified_by | string / null | 有权审批者的项目编号 |
| status | pending, active, denied, expired, withdrawn | 授权当前事件状态；续期或变更追加新事件 |
| expires_on | date / null | 授权按日的到期边界，日期包含当天 |
| withdrawn_on | date / null | 有效撤回的生效日 |
| processed_on | date / null | 撤回事务或核验处理日 |
| notes | string / null | 去标识的最小必要理由和审计说明 |
| effective_on | date | 授权状态事件实际生效日 |

### action_labels

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| label_id | string | 项目动作标签的固定编号 |
| digit | integer | 项目数字语义；仅确认目标或待定标签字段，负例可空 |
| variant | A, B | 同一数字的项目动作实现 A/B；未定为空 |
| spec_ver | 3.1 | 项目规范版本，独立于规范文献出版号 |
| source_ref | string | 原媒体或文献出处、动作示范页/词条引用，保留范围审查 |
| review_state | pending, approved, rejected | 标注、标签或区间的复核状态，按所处表解释 |

### annotation_log

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| annotation_id | string | 一次标签判定与审核记录 ID |
| sample_id | string | 物理资产或衍生资产随机唯一编号 |
| label_id | string / null | 项目动作标签的固定编号 |
| segment_id | string / null | 视频中的半开区间编号 |
| sample_kind | target, negative, transition, unknown | 目标、负例、过渡、未知；视频细分见区间 |
| review_state | pending, approved, rejected | 标注、标签或区间的复核状态，按所处表解释 |
| reviewer_id | string | 批准审核人项目编号 |
| reviewed_on | date | 标注复核日期 |

### segment_manifest

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| sample_id | string | 物理资产或衍生资产随机唯一编号 |
| segment_id | string | 视频中的半开区间编号 |
| t0_ms | integer | 从原 clip 起点相对毫秒 |
| t1_ms | integer | 排他性的区间结束时间，须核媒体时长 |
| segment_kind | stable, transition, no_hand, other | 稳定目标、过渡、无手或其他动作 |
| digit | integer / null | 项目数字语义；仅确认目标或待定标签字段，负例可空 |
| variant | A, B / null | 同一数字的项目动作实现 A/B；未定为空 |
| hand | L, R, U | 参与者实际左右手；未知 U，镜像是处理属性 |
| review_state | pending, approved, rejected | 标注、标签或区间的复核状态，按所处表解释 |
| annotator_1 | string / null | 第一个受控标注角色 ID |
| annotator_2 | string / null | 独立复核角色 ID |
| remarks | string / null | 经最小化的受控说明、媒介变换方法或核验备注 |

### dataset_registry

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| dataset_id | string | 冻结数据集版本编号 |
| spec_ver | 3.1 | 项目规范版本，独立于规范文献出版号 |
| state | draft, frozen, withdrawn | 数据集或模型生命周期，具体枚举按表解释 |
| manifest_hash | string / null | 该版本条目按 sample_id 排序，键排序、UTF-8 JSON 紧凑序列化后计算 SHA-256 |
| frozen_on | date / null | 冻结日期 |

### split_manifest

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| dataset_id | string | 冻结数据集版本编号 |
| sample_id | string | 物理资产或衍生资产随机唯一编号 |
| signer_id | string | 实际表达手语者的匿名项目编号，身份库发放 |
| dup_group | string / null | 复核后的近重复分组编号，未知为空 |
| sha256 | string | 媒体字节的 SHA-256 |
| split | train, dev, test | 按真正参与者确定的训练、开发或测试集合 |
| spec_ver | 3.1 | 项目规范版本，独立于规范文献出版号 |
| consent_check_date | date | 冻结前核验许可的日期 |
| train_consent_id | string | 冻结时通过的训练用途同意 ID，保留历史 |

### model_registry

| 字段 | 类型或值域 | 来源、用途 |
|---|---|---|
| model_id | string | 模型或包版本号 |
| dataset_id | string | 冻结数据集版本编号 |
| model_role | classifier, gate, package | 分类器、独立门控或部署包 |
| package_hash | string | 模型包的 SHA-256 |
| state | draft, internal, published, suspended | 数据集或模型生命周期，具体枚举按表解释 |
| code_sha | string | 训练或发布代码提交标识 |
| preprocess_ref | string | 训练和推理共用预处理版本 |
| threshold_ref | string | 仅由开发集标定的阈值版本 |
| label_map_ref | string | 模型输出索引和动作标签版本绑定 |
