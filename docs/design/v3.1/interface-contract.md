# I03 实时识别接口 v3.1

I03 为本地同进程边界。沿用 v3.0 的请求、帧和候选/状态，增加统一上下文和时钟追踪。API 的 Python 映射在 reference/recognition.py。

| 对象 | 字段 | 值与来源 |
|---|---|---|
| RequestKey | session_id, attempt_id, camera_epoch, model_id | 非空不透明会话、题次、包标识，非负整数世代。装入模型包后确定 model_id，切换需重新绑定请求。 |
| RecognitionRequest | key, mode, started_mono_ms, deadline_mono_ms | mode=gesture。控制器生成。初始窗口 3 s；重试的窗口由状态机重建。 |
| Frame | key, frame_seq, t_mono_ms, ROI input | 帧号在世代内从1递增，t_mono_ms 来自采集；缓冲区只在应用内存。参考测试 Frame 仅注入戳。 |
| StageResult | frame, infer_done_mono_ms, digit, gate, top1, top2, reason | 3.2 使用已验证模型和时戳；3.1 异常时分数不可信、推理时刻可空。数字整数0..10或空。 |
| RecognitionEvent | event_id, key, kind, frame_seq, t_mono_ms, infer_done_mono_ms, emitted_mono_ms, valid_until_mono_ms, digit, reason | event_id 会话内递增。kind 为 candidate 或 status。超时等无帧事件帧号和帧时间均为空。 |
| UiReceipt | event, ui_received_mono_ms | 业务层校验当前四元组、未过期及 event_id 递增后记录。默认内存。 |

时间均用同一进程单调毫秒。单调时刻不作为绝对日期存。采帧≤推理结束≤事件发出≤UI接收；早期预处理异常可以没有推理时间。仅在授权环境另做日志的前提下记录设备、环境、模型和阶段耗时。时间不跨机器直接相减。

- 3.1 合并当前请求与帧戳，验证裁剪清晰度及上下文，产出 ROI 或带戳异常。3.2 保留戳，补门控及分类结果。3.3 检查帧登记、序号、世代、0～300 ms 样本年龄和窗口。状态 reason 含 INVALID_FRAME、LOW_QUALITY、NO_HAND_OR_OUTSIDE、CLASSIFIER_UNAVAILABLE、TIMEOUT、CANDIDATE_EXPIRED、REVIEW_REQUIRED。设备错误或模型包失败由 I02/I03 边界适配成 CAMERA_UNAVAILABLE 或 MODEL_INVALID 并回退，当前参考仅实现窗口和事件。
- 关闭、暂停、退出、快速切题、模型切换和教师结束自动建议都撤销请求并递增世代。旧帧和旧候选在工作线程归来时仍需丢弃。后台真实设备释放由集成层完成，计算线程单执行位加最新帧槽。暂停恢复保持摄像关闭。
- 帧登记后才可返回结果，过旧、重复和乱序不能积累为有效稳定帧。默认至少 5 帧且间隔累计 400 ms，单帧时间差>180 ms重置。初始开发阈值 gate≥0.65、top1≥0.80、差值≥0.20，待开发集标定。候选5 s有效，首次拒绝/失效进入冷却，无效连续≥300 ms回到等待。累计两次失败转人工。相同机制由窗口策略模块执行。
- I04 的去重键是 (attempt_id, operation, nonce)。相同请求返回同一回执，相同键内容冲突则拒绝。候选必须已经显示且未失效才可确认。I05 仅允许有职责的教师，按 math 或 sign 字段追加复核，保留历史来源。切题后的旧提交无效。
- 教师确认手语不会改变数学结果；手语候选也不表示已经掌握数量。非摄像路径没有模型要求，可正常进行数学练习及教师观察。参考实现默认结束即清空状态，正式持久化在获得分目的许可后另行开发。

## 模型包

分类器和质量门控都使用随机初始化、独立参数。包保存 model_id、冻结 dataset_id/hash、代码提交、128×128 RGB 预处理版本、模型与门控权重哈希、标签版本、校准配置和阈值。使用相同 ROI、色彩、缩放/填充、归一化路径对比训练和推理张量。预处理元数据不从测试集估计。包合法性不成立或相机异常时保留无摄像练习。
