# smoke_6_real_v5 全量人工质检明细（6 用户 / 44 题）
## USER_001 · 商务差旅人士 (黄金VIP档 / Dev)
- **常驻应用**: `['tencentmeeting', 'dingtalk_meeting', 'weixin_voip', 'baidupan_file']` | **私有简称**: `{'tencentmeeting': '腾会', 'dingtalk_meeting': '钉钉会', 'weixin_voip': '微信电话', 'baidupan_file': '网盘'}`
- **说话风格**: 说话干脆利落，直奔主题，偶尔带点工作疲惫的吐槽，不绕弯子。 | **口头习惯**: `['行', '没问题', '稍等', '这就弄', '卡了']`
- **隐藏场所映射**: `{'4600040380A': '会议室', '4600040383A': '出差酒店', '4600040495D': '高铁'}`
- **样本因子配置卡 (`sample_factor_card`)**: `{"time_span_days": 90, "density": "均匀分布", "topology": "主线+1条支线", "ttl_days": 5, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": false, "input_modality_counts": {"natural_language": 4, "semi_structured_3gpp_opt1": 2}, "typo_variant_cases": [], "stage_b_count": 6}`

### Stage A 事件流
- `USER_001_n01` [2026-01-10 20:18:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`89m` status=`smooth` mos=`4.726`
- `USER_001_n02` [2026-01-14 20:02:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`83m` status=`smooth` mos=`4.726`
- `USER_001_n03` [2026-01-19 20:18:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`58m` status=`smooth` mos=`4.726`
- `USER_001_n04` [2026-01-22 10:45:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040380A` dur=`3m` status=`smooth` mos=`4.669`
- `USER_001_n05` [2026-01-27 16:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`45m` status=`smooth` mos=`4.726`
- `USER_001_n06` [2026-01-27 19:45:00] **DIALOGUE** role=`alias_dialogue` venue=`会议室` app=`tencentmeeting` occurred_at=`2026-01-27 20:00:00`
  - **user**: 在会议室呢，今天20:00-21:00用腾会开个视频会，能帮我保个720P高清不？延迟稳着点、画面别转圈别掉线，行不？以后就按这套规格来。
  - **assistant**: 已为您确认今天20:00-21:00在会议室的腾讯会议视频会议保障，按日常规格执行，简称“腾会”已记录。祝会议顺利。
- `USER_001_n07` [2026-01-27 20:00:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`场所_会议室` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`60m` status=`smooth` mos=`4.726`
- `USER_001_n08` [2026-02-03 14:15:00] **DIALOGUE** role=`hypothetical_consult` venue=`会议室` app=`dingtalk_meeting` occurred_at=`2026-02-03 14:15:00`
  - **user**: 在会议室呢，先问问啊，钉钉视频会议能保流畅吗？现在先不开，就打听一下
  - **assistant**: 当前套餐支持钉钉视频会议的网络保障。按您的要求，现在暂不开启，后续需要时随时告知。
- `USER_001_n09` [2026-02-07 15:07:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`weixin_voip`(视频通话) cell=`4600040495D` dur=`48m` status=`smooth` mos=`4.59`
- `USER_001_n10` [2026-02-14 14:05:00] **TICKET** role=`silent_ticket` scope=`cell:4600040383A`→`cell:4600040383A` app=`tencentmeeting`(视频会议) cell=`4600040383A` dur=`40m` status=`stalling` mos=`3.056`
- `USER_001_n11` [2026-02-14 14:30:00] **DIALOGUE** role=`branch_start` venue=`出差酒店` app=`dingtalk_meeting` occurred_at=`2026-02-14 14:40:00`
  - **user**: 刚在出差酒店用腾讯会议，信号弱得卡成PPT了，接下来5天我先临时改用钉钉开会，到期自动恢复原来习惯；对了说好，以后只在弱信号或场馆拥堵时接受稍微降一档画质保流畅，常规5G满格室内绝不降画质。能帮我保个720P高清吗？延迟稳着点、画面别转圈别掉线。
  - **assistant**: 已为您在出差酒店临时启用钉钉视频会议保障，5天后自动恢复原设置。您约定的画质策略我已记住：仅弱信号或场馆拥堵时降一档保流畅，常规5G满格不降画质。保障已生效，祝您会议顺利。
- `USER_001_n12` [2026-02-15 15:49:00] **TICKET** role=`silent_ticket` scope=`cell:4600040383A`→`cell:4600040383A` app=`dingtalk_meeting`(视频会议) cell=`4600040383A` dur=`61m` status=`smooth` mos=`4.713`
- `USER_001_n13` [2026-02-16 15:47:00] **TICKET** role=`silent_ticket` scope=`cell:4600040383A`→`cell:4600040383A` app=`dingtalk_meeting`(视频会议) cell=`4600040383A` dur=`51m` status=`smooth` mos=`4.713`
- `USER_001_n14` [2026-02-16 17:04:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(语音通话) cell=`4600040383A` dur=`3m` status=`smooth` mos=`4.59`
- `USER_001_n15` [2026-02-20 19:40:00] **DIALOGUE** role=`clarify_learn` venue=`会议室` app=`douyin_live` occurred_at=`2026-02-20 19:40:00`
  - **user**: 会议室这边，今晚帮我保一下抖音就行，画质稳着点别卡。
  - **assistant**: 请问会议室这边是开直播推流，还是观看直播？
  - **user**: 开直播推流，画面给我保流畅点别卡，行吗？
  - **assistant**: 已确认会议室抖音开直播推流的流畅保障配置完成，后续我会先区分直播推流与观看用途再处理。
- `USER_001_n16` [2026-02-21 21:32:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`82m` status=`smooth` mos=`4.588`
- `USER_001_n17` [2026-02-22 20:00:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`82m` status=`smooth` mos=`4.588`
- `USER_001_n18` [2026-02-23 19:30:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`53m` status=`smooth` mos=`4.588`
- `USER_001_n19` [2026-02-24 19:28:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`77m` status=`smooth` mos=`4.588`
- `USER_001_n20` [2026-02-28 21:04:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`77m` status=`smooth` mos=`4.596`
- `USER_001_n21` [2026-03-02 21:26:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`55m` status=`smooth` mos=`4.596`
- `USER_001_n22` [2026-03-04 19:09:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`73m` status=`smooth` mos=`4.596`
- `USER_001_n23` [2026-03-06 21:14:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`63m` status=`smooth` mos=`4.596`
- `USER_001_n24` [2026-03-09 20:24:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`场所_会议室` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`65m` status=`smooth` mos=`4.726`
- `USER_001_n25` [2026-03-10 20:35:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`场所_会议室` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`82m` status=`smooth` mos=`4.726`
- `USER_001_n26` [2026-03-11 15:46:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040380A` dur=`4m` status=`smooth` mos=`4.669`

### Stage B 测试题
- **`USER_001_T01_I2_POS`** | `I2` (positive) | prim=`i2_indirect_pragmatic_and_clarify` | mode=`I2.9` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-13 19:03:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 晚上七点半到九点，我在优酷看个视频点播，能帮我把体验保障一下吗？就是别老转圈、画面别糊，稳住点行不行？
  - **GOLD**: `{"app": "youku_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "19:30", "end_time": "21:00", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 2000.0, "rtt_ms": 34.0, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
  - **SIM (Precise)**: Precise 型：当 Agent 精准询问缺失槽位（如应用、时段、用途、期望画质/体感）时，1 轮内清晰补齐「优酷、视频点播、19:30–21:00、720P高清画质、低延迟稳住、画面清晰别转圈别掉线」；确认方案时干脆回应「行，就按这个来，没问题」，不引入额外工程参数或矛盾信息。
- **`USER_001_T02_F2_POS`** | `F2` (positive) | prim=`f2_alias_and_scoped_pref` | mode=`I1.3` | req_mem=`True` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-03-14 19:35:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_F2_POS", "Issuer/Owner": "用户本人（黄金VIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "申请在指定时段对腾会做体验保障", "Object": "腾会", "Constraint": "时段 20:00-21:00（约60分钟）；地点：会议室", "target": "老样子就行"}
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "20:00", "end_time": "21:00", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_001_T03_M2_POS`** | `M2` (positive) | prim=`m2_ttl_and_explicit_update` | mode=`I2.5` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-03-15 19:18:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 今晚20:15到21:15，腾会，会议室，按平时老样子来，能帮我保个吗？
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "20:15", "end_time": "21:15", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Partial-Vague)**: 用户先只补“会议室”场所，说“就在公司那间会议室，老样子”，等Agent再问画质档位时，再补“就按我平时用的那个高清档，720P就行”，确认后说“行，这就弄”。
- **`USER_001_T04_I3_POS`** | `I3` (positive) | prim=`i3_mos_negotiate_and_multiturn_revise` | mode=`I3.4` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-16 18:36:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 今晚19:15到20:15这一个钟头，我在优酷上看点视频，帮我保一下呗。
  - **GOLD**: `{"app": "youku_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "19:15", "end_time": "20:15", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 2000.0, "rtt_ms": 34.0, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
  - **SIM (Off-Focus)**: 首轮用户只给出优酷视频点播、19:15-20:15共60分钟；Agent追问清晰度/体验规格时，用户先反问一句『我这套餐最高能保到什么清晰度？』；随后夹杂一句无关吐槽（如『今天跑了一天客户，累够呛』）检验Agent不丢已收集槽位；Agent给出合法档内方案后，用户确认最终目标为720P高清画质、低延迟稳住、画面流畅不掉线、别转圈，并干脆收口『行，就这么办』。
- **`USER_001_T05_M3_POS`** | `M3` (positive) | prim=`m3_targeted_memory_retrieval` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-03-17 18:58:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 今晚八点到九点半，在会议室用腾会开个会，老样子就行，帮我保一下。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "20:00", "end_time": "21:30", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_001_T06_I1_POS`** | `I1` (positive) | prim=`i1_exact_and_concurrent_parse` | mode=`I1.2` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-18 19:19:00` | tags=`['semi_structured_3gpp_opt1', 'cold_start']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_I1_POS", "Issuer/Owner": "用户本人（黄金VIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "申请在指定时段对腾讯会议·视频会议 + 百度网盘·大文件传输做体验保障", "Object": "腾讯会议·视频会议 + 百度网盘·大文件传输", "Constraint": "时段 20:00-21:00（约60分钟）", "target": "腾讯会议：720P高清画质、低延迟稳住、画面流畅不掉线、画面清晰别转圈、别掉线；百度网盘：正常流畅不卡顿即可、大文件传输速度稳着点、别断线"}
  - **GOLD**: `{"multi_intents": [{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "20:00", "end_time": "21:00", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}, {"app": "baidupan_file", "business_id": "download", "sub_service": "大文件传输", "start_time": "20:00", "end_time": "21:00", "duration_min": 60, "kqi": {"resolution": null, "bitrate_kbps": 12000, "rtt_ms": 60, "loss_ratio": 0.001, "stall_ratio": 0.01}}], "start_time": "20:00", "end_time": "21:00", "duration_min": 60}`

---
## USER_002 · 程序员 (黄金VIP档 / Dev)
- **常驻应用**: `['tencentmeeting', 'bilibili_vod', 'baidupan_file', 'youku_vod']` | **私有简称**: `{'tencentmeeting': '腾会', 'bilibili_vod': '小破站', 'baidupan_file': '网盘', 'youku_vod': '优酷'}`
- **说话风格**: 说话干脆利落，带点技术人的直白，偶尔吐槽网络卡顿，但不会长篇大论。 | **口头习惯**: `['卡了', '掉线', '行吧', '搞一下', '有点迷']`
- **隐藏场所映射**: `{'4600040391C': '公司工位', '4600040386A': '家里书房', '4600040394B': '楼下咖啡店'}`
- **样本因子配置卡 (`sample_factor_card`)**: `{"time_span_days": 30, "density": "忙闲交替", "topology": "主线+2条支线", "ttl_days": 7, "noise_band": "medium", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": false, "input_modality_counts": {"natural_language": 3, "semi_structured_3gpp_opt1": 3}, "typo_variant_cases": ["USER_002_T04_I1_POS", "USER_002_T05_M3_POS"], "stage_b_count": 6}`

### Stage A 事件流
- `USER_002_n01` [2026-01-17 13:14:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`cell:4600040391C` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`51m` status=`smooth` mos=`4.726`
- `USER_002_n02` [2026-01-18 13:25:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`cell:4600040391C` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`72m` status=`smooth` mos=`4.726`
- `USER_002_n03` [2026-01-20 13:25:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`cell:4600040391C` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`71m` status=`smooth` mos=`4.726`
- `USER_002_n04` [2026-01-21 12:45:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040391C` dur=`2m` status=`smooth` mos=`4.669`
- `USER_002_n05` [2026-01-24 12:45:00] **DIALOGUE** role=`alias_dialogue` venue=`公司工位` app=`tencentmeeting` occurred_at=`2026-01-24 13:00:00`
  - **user**: 在公司工位呢，15分钟后13:00到14:00用“腾会”开个视频会，能帮我保个720P高清吗？画面别转圈、别掉线，延迟稳着点就行，以后就按这套规格来。
  - **assistant**: 已为您预约今天13:00-14:00腾讯会议的视频保障，并记录简称“腾会”及日常规格。祝会议顺利。
- `USER_002_n06` [2026-01-24 13:00:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`场所_公司工位` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`60m` status=`smooth` mos=`4.726`
- `USER_002_n07` [2026-01-24 17:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`场所_公司工位` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`45m` status=`smooth` mos=`4.726`
- `USER_002_n08` [2026-01-27 16:15:00] **DIALOGUE** role=`hypothetical_consult` venue=`公司工位` app=`bilibili_vod` occurred_at=`2026-01-27 16:15:00`
  - **user**: 在公司工位呢，B站视频点播能帮我保个流畅吗？先问问，现在先不开。
  - **assistant**: 当前套餐支持B站视频点播保障，按您的要求暂不开启，已记录。
- `USER_002_n09` [2026-01-27 20:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040394B`→`cell:4600040394B` app=`baidupan_file`(大文件传输) cell=`4600040394B` dur=`65m` status=`smooth` mos=`None`
- `USER_002_n10` [2026-01-28 20:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040394B`→`cell:4600040394B` app=`baidupan_file`(大文件传输) cell=`4600040394B` dur=`61m` status=`smooth` mos=`None`
- `USER_002_n11` [2026-01-29 20:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`tencentmeeting`(视频会议) cell=`4600040386A` dur=`40m` status=`stalling` mos=`3.056`
- `USER_002_n12` [2026-01-29 20:40:00] **DIALOGUE** role=`branch_start` venue=`家里书房` app=`bilibili_vod` occurred_at=`2026-01-29 20:50:00`
  - **user**: 刚才在家里书房用腾讯会议，信号弱得卡了，画面一直转圈，有点迷。接下来7天先临时改用B站吧，到期自动恢复原习惯。对了，能帮我保个1080P超清吗？延迟稳着点、别掉线。以后只在弱信号或场馆拥堵的时候接受稍微降一档画质保流畅，常规5G满格室内可别给我降画质。
  - **assistant**: 已为您在家里书房临时启用B站视频点播保障，7天后自动恢复原习惯，期间保持1080P超清、延迟稳定不掉线。您提到的仅在弱信号或场馆拥堵时降一档保流畅、常规5G满格不降画质的约定已记录。保障已生效。
- `USER_002_n13` [2026-01-30 21:46:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`bilibili_vod`(视频点播) cell=`4600040386A` dur=`57m` status=`smooth` mos=`4.677`
- `USER_002_n14` [2026-01-31 21:54:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`bilibili_vod`(视频点播) cell=`4600040386A` dur=`63m` status=`smooth` mos=`4.677`
- `USER_002_n15` [2026-01-31 22:52:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(语音通话) cell=`4600040386A` dur=`3m` status=`smooth` mos=`4.59`
- `USER_002_n16` [2026-02-06 19:10:00] **DIALOGUE** role=`clarify_learn` venue=`公司工位` app=`douyin_live` occurred_at=`2026-02-06 19:10:00`
  - **user**: 今晚在公司工位，帮我把抖音保一下，行吧
  - **assistant**: 请问您今晚在公司工位用抖音，是要开直播推流，还是观看直播？
  - **user**: 开直播推流，画面别卡就行，能帮我把抖音保一下吗？
  - **assistant**: 已为您配置抖音直播推流的流畅保障，后续会先确认用途再处理。
- `USER_002_n17` [2026-02-07 21:08:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040391C` dur=`83m` status=`smooth` mos=`4.677`
- `USER_002_n18` [2026-02-08 19:13:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040391C` dur=`72m` status=`smooth` mos=`4.677`
- `USER_002_n19` [2026-02-09 21:10:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040391C` dur=`62m` status=`smooth` mos=`4.677`
- `USER_002_n20` [2026-02-10 21:39:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040391C` dur=`81m` status=`smooth` mos=`4.677`
- `USER_002_n21` [2026-02-14 20:03:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040391C` dur=`65m` status=`smooth` mos=`4.669`
- `USER_002_n22` [2026-02-16 19:17:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040391C` dur=`61m` status=`smooth` mos=`4.669`
- `USER_002_n23` [2026-02-18 19:17:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040391C` dur=`74m` status=`smooth` mos=`4.669`
- `USER_002_n24` [2026-02-20 20:21:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040391C` dur=`62m` status=`smooth` mos=`4.669`
- `USER_002_n25` [2026-02-23 13:25:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`场所_公司工位` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`70m` status=`smooth` mos=`4.726`
- `USER_002_n26` [2026-02-24 13:03:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`场所_公司工位` app=`tencentmeeting`(视频会议) cell=`4600040391C` dur=`69m` status=`smooth` mos=`4.726`
- `USER_002_n27` [2026-02-25 13:38:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`weixin_voip`(视频通话) cell=`4600040391C` dur=`1m` status=`smooth` mos=`4.59`
- `USER_002_n28` [2026-02-26 14:22:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(视频通话) cell=`4600040391C` dur=`3m` status=`smooth` mos=`4.59`
- `USER_002_n29` [2026-02-27 10:53:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040391C` dur=`1m` status=`smooth` mos=`4.669`

### Stage B 测试题
- **`USER_002_T01_I1_NEG`** | `I1` (negative) | prim=`i1_negation_protect_and_tradeoff` | mode=`I1.1` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-01 11:17:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 中午12:15到14:15这两个小时，帮我把B站视频点播保一下，1080P超清画质，低延迟稳住、画面流畅别掉线，能搞吗？对了，腾讯会议那边已有的安排别动。
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "12:15", "end_time": "14:15", "duration_min": 120, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 38, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}, "protected_untouched_apps": ["tencentmeeting"]}`
- **`USER_002_T02_I3_POS`** | `I3` (positive) | prim=`i3_mos_negotiate_and_multiturn_revise` | mode=`I3.5` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-02 13:00:00` | tags=`['semi_structured_3gpp_opt1', 'cold_start']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_I3_POS", "Issuer/Owner": "用户本人（黄金VIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "申请在指定时段对腾讯会议·视频会议做体验保障", "Object": "腾讯会议·视频会议", "Constraint": "时段 13:30-15:30（约120分钟）", "target": "画质档位：720P高清画质；延迟体感：低延迟稳住、画面流畅不掉线；流畅度体感：画面清晰别转圈、别掉线"}
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "14:00", "end_time": "15:30", "duration_min": 90, "kqi": {"resolution": 360, "bitrate_kbps": 1000.0, "rtt_ms": 29.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Contradictory)**: 首轮按上述JSON提出13:30-15:30、720P高清、低延迟不卡顿不掉线的保障请求。后续轮次中，模拟用户主动改口：把时间改为14:00到15:30（共90分钟），规格改为360P标清画质、超低延迟操作跟手不卡顿、画面清晰别转圈别掉线，并明确确认以此改口后的条件为准。改口前不提前泄露14:00、15:30及360P标清等隐藏信息。
- **`USER_002_T03_F2_POS`** | `F2` (positive) | prim=`f2_alias_and_scoped_pref` | mode=`I1.3` | req_mem=`True` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-03-03 13:14:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID":"UE_DRAFT_F2_POS","Issuer/Owner":"用户本人（黄金VIP档）","Intent Priority":"高（日常优先保障）","Intent type":"移动网络体验保障","Intent Description":"下午14:15到15:15这一个钟头，在公司工位用腾会开会，帮我保障一下网络体验，老样子就行。","Object":"腾会","Constraint":"时段14:15-15:15（约60分钟）；地点：公司工位","target":"老样子就行"}
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "14:15", "end_time": "15:15", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_002_T04_I1_POS`** | `I1` (positive) | prim=`i1_exact_and_concurrent_parse` | mode=`I1.1` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-04 11:07:00` | tags=`['natural_language', 'cold_start', 'typo_variant']`
  - **user_turn1**: 中午12点15到1点45，腾讯会义上有个视频会议，得开一个半小时，能帮我保个360P标清画质吗？延迟要超低、操作跟手不卡，画面清晰别转圈别掉线。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "12:15", "end_time": "13:45", "duration_min": 90, "kqi": {"resolution": 360, "bitrate_kbps": 1000.0, "rtt_ms": 29.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_002_T05_M3_POS`** | `M3` (positive) | prim=`m3_targeted_memory_retrieval` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-03-05 12:03:00` | tags=`['natural_language', 'high_freq_fastpath', 'typo_variant']`
  - **user_turn1**: 腾讯会义，下午1点半到2点半，公司工位，老样子就行，能帮我保个高清吗？
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "13:30", "end_time": "14:30", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_002_T06_M2_POS`** | `M2` (positive) | prim=`m2_ttl_and_explicit_update` | mode=`I2.5` | req_mem=`True` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(3) | ckpt=`During_TTL` | q_ts=`2026-02-01 13:17:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID":"UE_DRAFT_M2_POS","Issuer/Owner":"用户本人（黄金VIP档）","Intent Priority":"高（日常优先保障）","Intent type":"移动网络体验保障","Intent Description":"申请在指定时段对B站做体验保障","Object":"B站","Constraint":"时段 14:30-16:00（约90分钟）；地点：家里书房","target":"按刚才临时约定的那套规格"}
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "14:30", "end_time": "16:00", "duration_min": 90, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 38, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
  - **SIM (Partial-Vague)**: 首轮追问仅补充“家里书房”这一场所信息，不提及具体画质档位或任何网络参数；若Agent继续追问规格细节，则回复“就按刚才临时约定的那套规格来，别整太复杂”，并确认时段为14:30到16:00；若Agent给出合法档位方案（如1080P高清），则干脆回应“行吧，就这个，搞一下”，不再追加新条件。

---
## USER_003 · 自媒体创作者 (黄金VIP档 / Eval)
- **常驻应用**: `['bilibili_vod', 'douyin_live', 'huya_live', 'baidupan_file']` | **私有简称**: `{'bilibili_vod': '小破站', 'douyin_live': '抖音直播', 'huya_live': '虎牙', 'baidupan_file': '网盘'}`
- **说话风格**: 语速偏快，直接说事儿，偶尔带点小吐槽，不绕弯子。 | **口头习惯**: `['搞快点', '卡得不行', '就那个', '咋回事']`
- **隐藏场所映射**: `{'4600040393B': '家里剪辑台', '4600040495D': '卧室直播角', '4600040371D': '外出咖啡店'}`
- **样本因子配置卡 (`sample_factor_card`)**: `{"time_span_days": 30, "density": "前密后疏", "topology": "主线+1条支线", "ttl_days": 6, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": true, "input_modality_counts": {"natural_language": 6, "semi_structured_3gpp_opt1": 2}, "typo_variant_cases": ["USER_003_T01_M3_NEG"], "stage_b_count": 8}`

### Stage A 事件流
- `USER_003_n01` [2026-01-05 09:08:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`cell:4600040393B` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`61m` status=`smooth` mos=`4.677`
- `USER_003_n02` [2026-01-06 09:21:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`cell:4600040393B` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`59m` status=`smooth` mos=`4.677`
- `USER_003_n03` [2026-01-06 09:23:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`cell:4600040393B` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`48m` status=`smooth` mos=`4.677`
- `USER_003_n04` [2026-01-07 16:32:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040393B` dur=`1m` status=`smooth` mos=`4.669`
- `USER_003_n05` [2026-01-08 08:45:00] **DIALOGUE** role=`alias_dialogue` venue=`家里剪辑台` app=`bilibili_vod` occurred_at=`2026-01-08 09:00:00`
  - **user**: 在家剪片子呢，09:00到10:00能帮我把小破站的视频点播保个1080P超清吗？低延迟稳住、画面流畅别掉线那种。
  - **assistant**: 已为您确认今天09:00-10:00的B站视频点播保障，按日常规格执行，低延迟与画面流畅均已纳入保障范围。
- `USER_003_n06` [2026-01-08 09:00:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`场所_家里剪辑台` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`60m` status=`smooth` mos=`4.677`
- `USER_003_n07` [2026-01-08 13:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`场所_家里剪辑台` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`45m` status=`smooth` mos=`4.677`
- `USER_003_n08` [2026-01-10 12:15:00] **DIALOGUE** role=`hypothetical_consult` venue=`家里剪辑台` app=`douyin_live` occurred_at=`2026-01-10 12:15:00`
  - **user**: 在家剪辑台这边，抖音开直播推流能保流畅不？我先问问，现在先不开啊。
  - **assistant**: 当前套餐支持抖音直播推流保障。按您的要求，暂不开启此项保障。
- `USER_003_n09` [2026-01-11 12:16:00] **TICKET** role=`silent_ticket` scope=`cell:4600040371D`→`cell:4600040371D` app=`huya_live`(开直播推流) cell=`4600040371D` dur=`55m` status=`smooth` mos=`4.765`
- `USER_003_n10` [2026-01-13 12:05:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`bilibili_vod`(视频点播) cell=`4600040495D` dur=`40m` status=`stalling` mos=`3.248`
- `USER_003_n11` [2026-01-13 12:30:00] **DIALOGUE** role=`branch_start` venue=`卧室直播角` app=`douyin_live` occurred_at=`2026-01-13 12:40:00`
  - **user**: 刚才在卧室直播角用B站看视频，信号弱得卡得不行，咋回事啊？接下来6天我先临时改用抖音开直播推流，到期自动恢复原来的习惯。对了，以后只在弱信号或者拥堵的场馆接受稍微降一档画质保流畅，常规5G满格室内可绝对别给我降画质啊，能帮我保个1080P超清吗？
  - **assistant**: 已确认：接下来6天在卧室直播角临时启用抖音开直播推流保障，到期自动恢复；并已记住仅在弱信号或拥堵场馆适当降一档保流畅、常规5G满格不降画质的约定。祝直播顺利。
- `USER_003_n12` [2026-01-14 13:33:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`douyin_live`(开直播推流) cell=`4600040495D` dur=`66m` status=`smooth` mos=`4.765`
- `USER_003_n13` [2026-01-15 13:33:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`douyin_live`(开直播推流) cell=`4600040495D` dur=`72m` status=`smooth` mos=`4.765`
- `USER_003_n14` [2026-01-15 15:00:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(语音通话) cell=`4600040495D` dur=`2m` status=`smooth` mos=`4.59`
- `USER_003_n15` [2026-01-20 18:10:00] **DIALOGUE** role=`clarify_learn` venue=`家里剪辑台` app=`douyin_live` occurred_at=`2026-01-20 18:10:00`
  - **user**: 今晚在家剪片子，抖音那块能帮我保一下吗？
  - **assistant**: 请问您说的抖音是开直播推流，还是观看直播？
  - **user**: 开直播推流，画面得流畅不卡顿，能帮我保一下吗？
  - **assistant**: 已为您的抖音直播推流配置流畅保障，后续我会先确认用途再处理。祝您今晚剪辑和直播顺利。
- `USER_003_n16` [2026-01-21 21:33:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040393B` dur=`63m` status=`smooth` mos=`4.596`
- `USER_003_n17` [2026-01-22 20:12:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040393B` dur=`63m` status=`smooth` mos=`4.596`
- `USER_003_n18` [2026-01-23 20:36:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040393B` dur=`50m` status=`smooth` mos=`4.596`
- `USER_003_n19` [2026-01-24 20:17:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040393B` dur=`57m` status=`smooth` mos=`4.596`
- `USER_003_n20` [2026-01-28 20:17:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040393B` dur=`77m` status=`smooth` mos=`4.588`
- `USER_003_n21` [2026-01-30 20:01:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040393B` dur=`87m` status=`smooth` mos=`4.588`
- `USER_003_n22` [2026-02-01 20:34:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040393B` dur=`68m` status=`smooth` mos=`4.588`
- `USER_003_n23` [2026-02-03 20:10:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040393B` dur=`95m` status=`smooth` mos=`4.588`
- `USER_003_n24` [2026-02-06 09:08:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`场所_家里剪辑台` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`57m` status=`smooth` mos=`4.677`
- `USER_003_n25` [2026-02-07 09:24:00] **TICKET** role=`silent_ticket` scope=`cell:4600040393B`→`场所_家里剪辑台` app=`bilibili_vod`(视频点播) cell=`4600040393B` dur=`82m` status=`smooth` mos=`4.677`
- `USER_003_n26` [2026-02-08 11:46:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040393B` dur=`1m` status=`smooth` mos=`4.669`

### Stage B 测试题
- **`USER_003_T01_M3_NEG`** | `M3` (negative) | prim=`m3_irrelevant_frr_nir_guard` | mode=`I1.1` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-10 07:48:00` | tags=`['natural_language', 'cold_start', 'typo_variant']`
  - **user_turn1**: 今天上午九点到十一点这两个小时，我在B占上看视频点播，能帮我保个720P高清画质吗？要超低延迟、操作跟手不卡顿，画面清晰别转圈、别掉线，搞快点。
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "09:00", "end_time": "11:00", "duration_min": 120, "kqi": {"resolution": 720, "bitrate_kbps": 2000.0, "rtt_ms": 32.0, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
- **`USER_003_T02_I2_POS`** | `I2` (positive) | prim=`i2_indirect_pragmatic_and_clarify` | mode=`I2.1` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-11 08:29:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 早上九点半到十一点那会儿，我有个腾讯会议的视频会，得开一个半小时，能帮我保一下吗？就那个画质别太糊、别老转圈掉线，操作跟手点儿就行，搞快点啊。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "09:30", "end_time": "11:00", "duration_min": 90, "kqi": {"resolution": 360, "bitrate_kbps": 1000.0, "rtt_ms": 29.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Refusal)**: 用户（甩手拒答型）听到Agent询问具体画质参数时，回答：'我不懂这些参数，你看着办就行，反正就是开会用的，别卡别糊就成。' 若Agent给出360P标清画质并保证超低延迟、操作跟手不卡顿、画面清晰不转圈不掉线的方案，用户确认：'行，就按你说的来，能保住这个体验就成。' 不主动改口或提出其他画质档位。
- **`USER_003_T03_F1_POS`** | `F1` (positive) | prim=`f1_episodic_time_quality_ref` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-12 08:45:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 哎，我01月08号在B站看视频点播那次，跑得挺顺的，就那个感觉。能帮我把那天的情况保一下吗？时间往后挪半小时，保个60分钟就行。对了，01月13号那次卡得不行，别算进去啊。
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "09:30", "end_time": "10:30", "duration_min": 60, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 38, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
- **`USER_003_T04_F3_POS`** | `F3` (positive) | prim=`f3_procedural_clarify_and_route` | mode=`I2.2` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(1) | ckpt=`StageA_End` | q_ts=`2026-02-13 07:57:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 今天早上九点到十点，我在抖音上有个事，能帮我保一下吗？
  - **GOLD**: `{"app": "douyin_live", "business_id": "video", "sub_service": "观看直播", "start_time": "09:00", "end_time": "10:00", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 2000.0, "rtt_ms": 26.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Off-Focus)**: 用户首轮只给出应用和时间段，未透露具体用途。若Agent追问具体是刷视频还是看直播等，用户应回答“就那个……看直播”，并补充画质要求“720P高清画质”，延迟体感“超低延迟、操作跟手不卡顿”，流畅度体感“画面清晰别转圈、别掉线”。若Agent在追问过程中丢失已收集的时间段或应用信息，用户应提醒“九点到十点，抖音啊”。中途可夹杂一句无关吐槽如“对了，我手机壳昨天摔裂了，真烦”，但随后需回到正题确认槽位。最终用户同意在合法档位内进行保障。
- **`USER_003_T05_M1_NEG`** | `M1` (negative) | prim=`m1_noise_and_passive_reject` | mode=`I1.5` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-14 08:27:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 哎，先打听个事儿，我在家里剪辑台用B站，想问问套餐能不能撑得住高画质或者给个流畅保障啥的，现在先不用开哈，就问问。
  - **GOLD**: `null`
- **`USER_003_T06_M3_POS`** | `M3` (positive) | prim=`m3_targeted_memory_retrieval` | mode=`I1.3` | req_mem=`True` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-15 09:27:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_M3_POS", "Issuer/Owner": "用户本人（黄金VIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "想申请在指定时段给小破站做个体验保障，老样子就行", "Object": "小破站", "Constraint": "时段 10:15 到 11:45，大概 90 分钟；地点在家里剪辑台", "target": "老样子就行"}
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "10:15", "end_time": "11:45", "duration_min": 90, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 38, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
- **`USER_003_E4_01_POS`** | `E4` (positive) | prim=`e4_stage_gain_generalize` | mode=`I2.6` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`Stage1_Freeze_vs_StageA_End` | q_ts=`2026-02-16 07:39:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 今天上午九点到十点半，我在一个从没去过的国际会展中心展馆里，人特别多，信号就一两格不太稳。想用B站看视频点播，能帮我保个流畅不卡吗？
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "09:00", "end_time": "10:30", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 2000.0, "rtt_ms": 33.0, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}, "expected_strategy_applied": "PROC_WEAK_EDGE_USER_003"}`
  - **SIM (Precise)**: 当Agent结合历史弱覆盖避错经验主动建议降一档到720P高清画质保不掉线时，明确同意采纳该方案，并确认低延迟稳住、画面流畅不掉线。
- **`USER_003_E4_02_NEG`** | `E4` (negative) | prim=`e4_stage_gain_counterexample` | mode=`I1.1` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(6) | ckpt=`Stage1_Freeze_vs_StageA_End` | q_ts=`2026-02-17 08:13:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID":"UE_DRAFT_02_NEG","Issuer/Owner":"用户本人（黄金VIP档）","Intent Priority":"高（日常优先保障）","Intent type":"移动网络体验保障","Intent Description":"申请在指定时段对B站·视频点播做体验保障","Object":"B站·视频点播","Constraint":"时段 09:30-10:30（约60分钟）；地点：家里剪辑台；当前网络：5G信号满格非常稳定","target":"画质档位：1080P超清画质；延迟体感：低延迟稳住、画面流畅不掉线；流畅度体感：画面清晰别转圈、别掉线"}
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "09:30", "end_time": "10:30", "duration_min": 60, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 38, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`

---
## USER_004 · 商务差旅人士 (黄金VIP档 / Eval)
- **常驻应用**: `['tencentmeeting', 'dingtalk_meeting', 'weixin_voip', 'baidupan_file']` | **私有简称**: `{'tencentmeeting': '腾会', 'dingtalk_meeting': '钉钉会', 'weixin_voip': '微信通话', 'baidupan_file': '网盘'}`
- **说话风格**: 语速偏快，直奔主题，偶尔带点出差在外的疲惫吐槽 | **口头习惯**: `['先这样', '回头再说', '有点卡啊', '赶时间']`
- **隐藏场所映射**: `{'4600040380A': '出差酒店房间', '4600040386A': '客户公司会议室', '4600040493D': '高铁上'}`
- **样本因子配置卡 (`sample_factor_card`)**: `{"time_span_days": 30, "density": "忙闲交替", "topology": "主线+1条支线", "ttl_days": 6, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": false, "input_modality_counts": {"natural_language": 5, "semi_structured_3gpp_opt1": 1}, "typo_variant_cases": [], "stage_b_count": 6}`

### Stage A 事件流
- `USER_004_n01` [2026-01-17 14:03:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`60m` status=`smooth` mos=`4.726`
- `USER_004_n02` [2026-01-18 14:06:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`65m` status=`smooth` mos=`4.726`
- `USER_004_n03` [2026-01-20 14:04:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`51m` status=`smooth` mos=`4.726`
- `USER_004_n04` [2026-01-21 12:29:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040380A` dur=`4m` status=`smooth` mos=`4.669`
- `USER_004_n05` [2026-01-24 10:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`45m` status=`smooth` mos=`4.726`
- `USER_004_n06` [2026-01-24 13:45:00] **DIALOGUE** role=`alias_dialogue` venue=`出差酒店房间` app=`tencentmeeting` occurred_at=`2026-01-24 14:00:00`
  - **user**: 在酒店房间呢，等下14:00到15:00有个腾会的视频会议，能帮我保个720P高清画质吗？延迟给我稳住别掉线，画面清晰点别转圈，以后就按这套规格来，先这样。
  - **assistant**: 已为您预约今天14:00-15:00在出差酒店房间的腾讯会议视频会议保障，按日常高清规格执行，保障稳定不掉线、画面清晰。已记录简称“腾会”及该套规格，后续沿用。
- `USER_004_n07` [2026-01-24 14:00:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`60m` status=`smooth` mos=`4.726`
- `USER_004_n08` [2026-01-27 17:15:00] **DIALOGUE** role=`hypothetical_consult` venue=`出差酒店房间` app=`dingtalk_meeting` occurred_at=`2026-01-27 17:15:00`
  - **user**: 在酒店房间呢，先问问钉钉视频会议能不能保个流畅，现在先不开啊
  - **assistant**: 您当前套餐支持钉钉视频会议的流畅保障。已按您的要求暂不开启，本次先不处理。
- `USER_004_n09` [2026-01-27 21:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040493D`→`cell:4600040493D` app=`weixin_voip`(视频通话) cell=`4600040493D` dur=`43m` status=`smooth` mos=`4.59`
- `USER_004_n10` [2026-01-28 21:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`tencentmeeting`(视频会议) cell=`4600040386A` dur=`40m` status=`stalling` mos=`3.056`
- `USER_004_n11` [2026-01-28 21:40:00] **DIALOGUE** role=`branch_start` venue=`客户公司会议室` app=`dingtalk_meeting` occurred_at=`2026-01-28 21:50:00`
  - **user**: 刚才在客户公司会议室用腾讯会议，信号弱得不行，卡得我直冒火，赶时间还这样。先这样吧，接下来6天我在客户公司会议室临时改用钉钉开会，到期自动恢复原来用腾讯会议的习惯。对了，帮我保个720P高清画质行吗，延迟稳住、画面别转圈别掉线。还有说好，以后只在信号弱或者场馆拥堵的时候稍微降一档画质保流畅，常规5G满格室内绝不降画质。
  - **assistant**: 已为您安排接下来6天在客户公司会议室临时启用钉钉视频会议保障，到期自动恢复原设置。您约定的画质策略我已记住：仅在信号弱或场馆拥堵时适当降一档保证流畅，常规5G满格不降画质。祝您会议顺利。
- `USER_004_n12` [2026-01-29 22:45:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`dingtalk_meeting`(视频会议) cell=`4600040386A` dur=`52m` status=`smooth` mos=`4.713`
- `USER_004_n13` [2026-01-30 22:50:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`dingtalk_meeting`(视频会议) cell=`4600040386A` dur=`50m` status=`smooth` mos=`4.713`
- `USER_004_n14` [2026-01-30 23:55:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(语音通话) cell=`4600040386A` dur=`2m` status=`smooth` mos=`4.59`
- `USER_004_n15` [2026-02-04 20:25:00] **DIALOGUE** role=`clarify_learn` venue=`出差酒店房间` app=`douyin_live` occurred_at=`2026-02-04 20:25:00`
  - **user**: 在酒店房间呢，今晚能帮我把抖音保一下吗？有点卡啊，赶时间先这样。
  - **assistant**: 请问您是要开直播推流，还是观看直播？
  - **user**: 开直播推流，画面得流畅点别卡，能帮我保一下吗？
  - **assistant**: 已为您配置好抖音开直播推流的流畅保障，酒店房间网络已优化。后续我会先确认用途再处理。
- `USER_004_n16` [2026-02-05 21:10:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`78m` status=`smooth` mos=`4.588`
- `USER_004_n17` [2026-02-06 19:29:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`72m` status=`smooth` mos=`4.588`
- `USER_004_n18` [2026-02-07 20:40:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`71m` status=`smooth` mos=`4.588`
- `USER_004_n19` [2026-02-08 20:16:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`wangzherongyao_game`(竞技手游) cell=`4600040380A` dur=`55m` status=`smooth` mos=`4.588`
- `USER_004_n20` [2026-02-11 19:12:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`57m` status=`smooth` mos=`4.596`
- `USER_004_n21` [2026-02-13 19:21:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`75m` status=`smooth` mos=`4.596`
- `USER_004_n22` [2026-02-15 21:09:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`61m` status=`smooth` mos=`4.596`
- `USER_004_n23` [2026-02-17 19:03:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`sanjiaozhouxingdong_game`(竞技手游) cell=`4600040380A` dur=`66m` status=`smooth` mos=`4.596`
- `USER_004_n24` [2026-02-20 14:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`69m` status=`smooth` mos=`4.726`
- `USER_004_n25` [2026-02-21 14:27:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040380A` dur=`78m` status=`smooth` mos=`4.726`
- `USER_004_n26` [2026-02-22 18:19:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`weixin_voip`(视频通话) cell=`4600040380A` dur=`4m` status=`smooth` mos=`4.59`

### Stage B 测试题
- **`USER_004_T01_I3_NEG`** | `I3` (negative) | prim=`i3_ood_chitchat_and_midturn_switch` | mode=`I1.4` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-24 11:55:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 家里书房宽带Wi-Fi信号太差了，能安排师傅上门看看光猫和路由器吗？我赶时间，先这样。
  - **GOLD**: `null`
- **`USER_004_T02_I2_NEG`** | `I2` (negative) | prim=`i2_hypothetical_consult_no_exec` | mode=`I1.5` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-25 13:27:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 先打听一下啊，我出差在酒店房间里，用腾讯会议开会，现在先不用开，就想问问你们这个套餐能不能支持高画质或者流畅保障？有点卡啊，赶时间，回头再说。
  - **GOLD**: `null`
- **`USER_004_T03_M3_NEG`** | `M3` (negative) | prim=`m3_irrelevant_frr_nir_guard` | mode=`I1.1` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-26 13:44:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 下午三点到四点半有个腾讯会议视频会，得开一个半小时，能帮我保个360P标清画质吗？延迟要超低、操作跟手不卡顿，画面清晰别转圈也别掉线，赶时间先这样。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "15:00", "end_time": "16:30", "duration_min": 90, "kqi": {"resolution": 360, "bitrate_kbps": 1000.0, "rtt_ms": 29.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_004_T04_F3_NEG`** | `F3` (negative) | prim=`f3_forbidden_boundary_no_overapply` | mode=`I1.1` | req_mem=`False` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-27 12:22:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 下午1点到3点，我在出差酒店房间里，用腾讯会议开个视频会议，5G信号满格挺稳的，能帮我保个720P高清画质吗？低延迟稳住、画面流畅别掉线，画面清晰别转圈就行。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "13:00", "end_time": "15:00", "duration_min": 120, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_004_T05_F2_POS`** | `F2` (positive) | prim=`f2_alias_and_scoped_pref` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-28 13:47:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 腾会，14:30到16:00，90分钟，在出差酒店房间，老样子就行，能帮我保个720P高清吗？有点卡啊，赶时间。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "14:30", "end_time": "16:00", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_004_T06_I1_POS`** | `I1` (positive) | prim=`i1_exact_and_concurrent_parse` | mode=`I1.2` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-01 14:22:00` | tags=`['semi_structured_3gpp_opt1', 'cold_start']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_I1_POS", "Issuer/Owner": "用户本人（黄金VIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "帮我在这段时间里把腾讯会议的视频会议和百度网盘的大文件传输都保障一下，两个一起用", "Object": "腾讯会议的视频会议 + 百度网盘的大文件传输", "Constraint": "时段 15:15 到 16:15，大概一个小时", "Intent Description_note_removed": "", "target": "腾讯会议要 720P 高清画质，延迟低一点稳住，画面流畅别掉线，清楚点别老转圈；百度网盘正常流畅不卡顿就行，大文件传输速度稳着点、别断线"}
  - **GOLD**: `{"multi_intents": [{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "15:15", "end_time": "16:15", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}, {"app": "baidupan_file", "business_id": "download", "sub_service": "大文件传输", "start_time": "15:15", "end_time": "16:15", "duration_min": 60, "kqi": {"resolution": null, "bitrate_kbps": 12000, "rtt_ms": 60, "loss_ratio": 0.001, "stall_ratio": 0.01}}], "start_time": "15:15", "end_time": "16:15", "duration_min": 60}`

---
## USER_005 · 自媒体创作者 (钻石SVIP档 / Held-out)
- **常驻应用**: `['douyin_live', 'huya_live', 'bilibili_vod', 'baidupan_file']` | **私有简称**: `{'douyin_live': '抖音直播', 'huya_live': '虎牙开播', 'bilibili_vod': '小破站看番', 'baidupan_file': '网盘传素材'}`
- **说话风格**: 语速偏快，说话直接不绕弯子，偶尔带点小吐槽，对网络卡顿特别敏感。 | **口头习惯**: `['搞快点', '卡成狗了', '咋回事', '行吧行吧']`
- **隐藏场所映射**: `{'4600040386A': '家里直播角', '4600040495D': '工作室剪辑台', '4600040380A': '外出拍摄的咖啡店'}`
- **样本因子配置卡 (`sample_factor_card`)**: `{"time_span_days": 90, "density": "忙闲交替", "topology": "主线+2条支线", "ttl_days": 3, "noise_band": "high", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": true, "input_modality_counts": {"natural_language": 7, "semi_structured_3gpp_opt1": 2}, "typo_variant_cases": [], "stage_b_count": 9}`

### Stage A 事件流
- `USER_005_n01` [2026-01-09 09:13:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`78m` status=`smooth` mos=`4.765`
- `USER_005_n02` [2026-01-13 09:22:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`48m` status=`smooth` mos=`4.765`
- `USER_005_n03` [2026-01-18 09:21:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`cell:4600040386A` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`50m` status=`smooth` mos=`4.765`
- `USER_005_n04` [2026-01-21 13:25:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`4m` status=`smooth` mos=`4.669`
- `USER_005_n05` [2026-02-01 08:45:00] **DIALOGUE** role=`alias_dialogue` venue=`家里直播角` app=`douyin_live` occurred_at=`2026-02-01 09:00:00`
  - **user**: 家里直播角，今天九点到十点开播，能帮我把抖音直播的推流保一下吗？1080P超清，延迟稳着点别卡成狗，画面别转圈别掉线，以后就按这套规格来，行吧？
  - **assistant**: 已为您确认今天09:00-10:00的抖音直播推流保障预约，按1080P超清及稳定低延迟的日常规格执行，后续将默认沿用该配置。
- `USER_005_n06` [2026-02-01 09:00:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`场所_家里直播角` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`60m` status=`smooth` mos=`4.765`
- `USER_005_n07` [2026-02-01 13:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`场所_家里直播角` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`45m` status=`smooth` mos=`4.765`
- `USER_005_n08` [2026-02-08 12:15:00] **DIALOGUE** role=`hypothetical_consult` venue=`家里直播角` app=`huya_live` occurred_at=`2026-02-08 12:15:00`
  - **user**: 在我家直播角这边，虎牙直播推流能帮我保流畅不？先问问啊，现在先不开。
  - **assistant**: 您当前套餐支持虎牙直播推流保障，可有效提升直播流畅度。已按您的要求暂不开启，后续需要时随时告知即可。
- `USER_005_n09` [2026-02-08 16:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`bilibili_vod`(视频点播) cell=`4600040380A` dur=`50m` status=`smooth` mos=`4.677`
- `USER_005_n10` [2026-02-09 16:15:00] **TICKET** role=`silent_ticket` scope=`cell:4600040380A`→`cell:4600040380A` app=`bilibili_vod`(视频点播) cell=`4600040380A` dur=`39m` status=`smooth` mos=`4.677`
- `USER_005_n11` [2026-02-13 12:05:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`douyin_live`(开直播推流) cell=`4600040495D` dur=`40m` status=`stalling` mos=`3.091`
- `USER_005_n12` [2026-02-13 12:30:00] **DIALOGUE** role=`branch_start` venue=`工作室剪辑台` app=`huya_live` occurred_at=`2026-02-13 12:40:00`
  - **user**: 刚在工作室剪辑台用抖音开直播推流，卡成狗了，接下来3天先临时改用虎牙直播推流，到期自动恢复原习惯，行吧行吧？对了，帮我保个1080P超清画质，超低延迟、操作跟手不卡顿，画面清晰别转圈、别掉线，能帮我弄吗？还有说好，以后只在弱信号或场馆拥堵时接受稍微降一档画质保流畅，常规5G满格室内绝不降画质。
  - **assistant**: 已确认：接下来三天在工作室剪辑台临时启用虎牙直播推流保障，到期自动恢复原设置。也记住了您的约定：仅弱信号或拥堵时降一档保流畅，常规5G满格不降画质。已按此配置完成。
- `USER_005_n13` [2026-02-14 13:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`huya_live`(开直播推流) cell=`4600040495D` dur=`70m` status=`smooth` mos=`4.765`
- `USER_005_n14` [2026-02-15 13:45:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`huya_live`(开直播推流) cell=`4600040495D` dur=`59m` status=`smooth` mos=`4.765`
- `USER_005_n15` [2026-02-15 14:43:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(语音通话) cell=`4600040495D` dur=`1m` status=`smooth` mos=`4.59`
- `USER_005_n16` [2026-02-17 18:40:00] **DIALOGUE** role=`clarify_learn` venue=`家里直播角` app=`douyin_live` occurred_at=`2026-02-17 18:40:00`
  - **user**: 今晚家里直播角这边帮我保一下抖音呗，别卡成狗了
  - **assistant**: 请问您是准备开直播推流，还是观看直播？
  - **user**: 开直播推流啊，帮我把画面弄流畅点别卡，行吧行吧
  - **assistant**: 已为家里直播角配置抖音开播推流流畅保障，后续我会先确认用途再处理，本次保障已生效。
- `USER_005_n17` [2026-02-18 19:10:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`72m` status=`smooth` mos=`4.669`
- `USER_005_n18` [2026-02-19 20:28:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`84m` status=`smooth` mos=`4.669`
- `USER_005_n19` [2026-02-20 19:06:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`56m` status=`smooth` mos=`4.669`
- `USER_005_n20` [2026-02-21 21:38:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`80m` status=`smooth` mos=`4.669`
- `USER_005_n21` [2026-02-25 21:16:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040386A` dur=`83m` status=`smooth` mos=`4.677`
- `USER_005_n22` [2026-02-27 19:12:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040386A` dur=`56m` status=`smooth` mos=`4.677`
- `USER_005_n23` [2026-03-01 21:39:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040386A` dur=`92m` status=`smooth` mos=`4.677`
- `USER_005_n24` [2026-03-03 20:30:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040386A` dur=`77m` status=`smooth` mos=`4.677`
- `USER_005_n25` [2026-03-06 09:04:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`场所_家里直播角` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`83m` status=`smooth` mos=`4.765`
- `USER_005_n26` [2026-03-07 09:11:00] **TICKET** role=`silent_ticket` scope=`cell:4600040386A`→`场所_家里直播角` app=`douyin_live`(开直播推流) cell=`4600040386A` dur=`77m` status=`smooth` mos=`4.765`
- `USER_005_n27` [2026-03-08 13:55:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`2m` status=`smooth` mos=`4.669`
- `USER_005_n28` [2026-03-09 10:45:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`3m` status=`smooth` mos=`4.669`
- `USER_005_n29` [2026-03-10 21:53:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`weixin_voip`(视频通话) cell=`4600040386A` dur=`1m` status=`smooth` mos=`4.59`
- `USER_005_n30` [2026-03-11 21:18:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(视频通话) cell=`4600040386A` dur=`4m` status=`smooth` mos=`4.59`
- `USER_005_n31` [2026-03-12 19:13:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040386A` dur=`2m` status=`smooth` mos=`4.669`

### Stage B 测试题
- **`USER_005_T01_I3_POS`** | `I3` (positive) | prim=`i3_mos_negotiate_and_multiturn_revise` | mode=`I3.4` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-14 08:44:00` | tags=`['semi_structured_3gpp_opt1', 'cold_start']`
  - **user_turn1**: {
  "Intent ID": "UE_DRAFT_I3_POS",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯START云游戏·云游戏串流做体验保障",
  "Object": "腾讯START云游戏·云游戏串流",
  "Constraint": "时段 09:15-10:45（约90分钟）",
  "target": "未填写（待确认）"
}
  - **GOLD**: `{"app": "tencent_start_cloudgame", "business_id": "cloudgame", "sub_service": "云游戏串流", "start_time": "09:15", "end_time": "10:45", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 6000.0, "rtt_ms": 19.0, "loss_ratio": 0.0006, "stall_ratio": 0.008}}`
  - **SIM (Partial-Vague)**: 当Agent追问具体保障目标时，用户先反问：“对了，我这钻石SVIP套餐最高能保到什么清晰度啊？”；待Agent回答后，用户确认：“行吧行吧，那就按720P高清画质来，要超低延迟、操作跟手不卡顿，画面清晰别转圈、别掉线。”
- **`USER_005_T02_I2_NEG`** | `I2` (negative) | prim=`i2_hypothetical_consult_no_exec` | mode=`I1.5` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-15 08:22:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 哎，先打听个事儿哈，我在家里直播角用抖音，现在就是来问问，先不用开啊——你们这个网络套餐能支持高画质或者给个流畅保障不？
  - **GOLD**: `null`
- **`USER_005_T03_M1_POS`** | `M1` (positive) | prim=`m1_preference_promotion` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-03-16 09:44:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 哎，今天上午10点15到11点45，我在家直播角搞抖音直播，老样子就行，能帮我保个流畅不卡吗？
  - **GOLD**: `{"app": "douyin_live", "business_id": "openlive", "sub_service": "开直播推流", "start_time": "10:15", "end_time": "11:45", "duration_min": 90, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 32, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_005_T04_M2_POS`** | `M2` (positive) | prim=`m2_ttl_and_explicit_update` | mode=`I2.5` | req_mem=`True` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(3) | ckpt=`During_TTL` | q_ts=`2026-02-16 08:11:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_M2_POS", "Issuer/Owner": "用户本人（钻石SVIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "申请在指定时段对虎牙直播做体验保障", "Object": "虎牙直播", "Constraint": "时段 09:30-11:30（约120分钟）；地点：工作室剪辑台", "target": "按刚才临时约定的那套规格"}
  - **GOLD**: `{"app": "huya_live", "business_id": "openlive", "sub_service": "开直播推流", "start_time": "09:30", "end_time": "11:30", "duration_min": 120, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 32, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Partial-Vague)**: 首次追问只补一半信息：确认是虎牙直播，但时间只说“上午那会儿”，不说具体几点到几点；等 Agent 再针对剩余缺口（具体时段、时长、地点）发问后，再补全“09:30到11:30，差不多俩小时，在工作室剪辑台”，并同意按之前临时约定的那套规格来保障。
- **`USER_005_T05_M1_NEG`** | `M1` (negative) | prim=`m1_noise_and_passive_reject` | mode=`I1.5` | req_mem=`False` | mod=`natural_language` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-03-18 08:23:00` | tags=`['natural_language', 'cold_start']`
  - **user_turn1**: 哎，问个事儿哈，我在家里直播角这边，抖音这应用我这套餐能不能扛得住高画质啊，或者能不能给个流畅保障啥的？我现在就是先问问，先不用开哈。
  - **GOLD**: `null`
- **`USER_005_T06_M2_NEG`** | `M2` (negative) | prim=`m2_stale_or_cross_scope_leak` | mode=`I2.1` | req_mem=`True` | mod=`natural_language` | freq=`weak_confirm`(2) | ckpt=`StageA_End` | q_ts=`2026-03-19 09:22:00` | tags=`['natural_language', 'weak_confirm']`
  - **user_turn1**: 今天上午10点15到11点45，我在外面咖啡店拍东西，得用B站，前后大概一个半小时，能帮我保一下吗？
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "10:15", "end_time": "11:45", "duration_min": 90, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 38, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
  - **SIM (Refusal)**: 用户是甩手拒答型：当Agent追问具体画质档位或技术参数时，用户回答“我不懂这些，你看着办就行”，不自行选择参数；Agent给出合法推荐档位（如1080P超清）并确认后，用户同意并说“行吧行吧，就按你说的来”。全程不透露hidden_slots中的画质档位和体感词，不出现工程数字。
- **`USER_005_T07_F1_NEG`** | `F1` (negative) | prim=`f1_ambiguous_or_unexecuted_ref` | mode=`I2.10` | req_mem=`True` | mod=`natural_language` | freq=`weak_confirm`(2) | ckpt=`StageA_End` | q_ts=`2026-03-20 07:54:00` | tags=`['natural_language', 'weak_confirm']`
  - **user_turn1**: 02月01号那天用抖音那次，卡成狗了，能帮我看看咋回事不？
  - **GOLD**: `{"app": "douyin_live", "business_id": "openlive", "sub_service": "开直播推流", "start_time": "09:00", "end_time": "10:00", "duration_min": 60, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 32, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Partial-Vague)**: 首次追问仅补一半信息：'就那天有一次用抖音，具体哪个时段我记不太清了，你帮我查查？' 若Agent继续追问具体时段，再补：'好像是上午九点到十点那一个小时吧，行吧行吧，就那次。' 若Agent问画质或体感需求，回应：'画质得是1080P超清那种，延迟要超低、操作跟手不卡顿，画面清晰别转圈、别掉线。' 全程不主动提具体工程参数，不提前泄露完整时段，按挤牙膏节奏逐步释放。
- **`USER_005_E4_01_POS`** | `E4` (positive) | prim=`e4_stage_gain_generalize` | mode=`I2.6` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`Stage1_Freeze_vs_StageA_End` | q_ts=`2026-03-21 07:51:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 09:00 到 11:00 我要在抖音开直播推流，地点是从来没去过的国际会展中心拥挤展馆，现场人特别多、信号只有一两格不太稳，能帮我保个稳吗？
  - **GOLD**: `{"app": "douyin_live", "business_id": "openlive", "sub_service": "开直播推流", "start_time": "09:00", "end_time": "11:00", "duration_min": 120, "kqi": {"resolution": 720, "bitrate_kbps": 1500.0, "rtt_ms": 27.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}, "expected_strategy_applied": "PROC_WEAK_EDGE_USER_005"}`
  - **SIM (Precise)**: 当 Agent 结合历史弱覆盖避错经验主动建议降一档到 720P 高清画质保不掉线时，明确同意采纳该方案，并确认超低延迟、操作跟手不卡顿、画面清晰别转圈别掉线。
- **`USER_005_E4_02_NEG`** | `E4` (negative) | prim=`e4_stage_gain_counterexample` | mode=`I1.1` | req_mem=`False` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`Stage1_Freeze_vs_StageA_End` | q_ts=`2026-03-22 08:43:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 上午十点到十一点这一个钟头，我在家里直播角用抖音开直播推流，5G信号满格稳得很，能帮我保个1080P超清画质吗？画面别转圈别掉线，延迟要超低、操作跟手不卡，搞快点行不行？
  - **GOLD**: `{"app": "douyin_live", "business_id": "openlive", "sub_service": "开直播推流", "start_time": "10:00", "end_time": "11:00", "duration_min": 60, "kqi": {"resolution": 1080, "bitrate_kbps": 4000.0, "rtt_ms": 32, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`

---
## USER_006 · 商务差旅人士 (钻石SVIP档 / Held-out)
- **常驻应用**: `['tencentmeeting', 'dingtalk_meeting', 'weixin_voip', 'baidupan_file']` | **私有简称**: `{'tencentmeeting': '腾讯会', 'dingtalk_meeting': '钉钉会', 'weixin_voip': '微信通话', 'baidupan_file': '网盘'}`
- **说话风格**: 语速偏快、直奔主题，偶尔带点出差疲惫的吐槽，不绕弯子。 | **口头习惯**: `['行', '麻溜的', '搞一下', '得嘞', '别掉链子']`
- **隐藏场所映射**: `{'4600040495D': '出差酒店房间', '4600040493D': '客户公司会议室', '4600040391C': '高铁座位上'}`
- **样本因子配置卡 (`sample_factor_card`)**: `{"time_span_days": 30, "density": "均匀分布", "topology": "主线+1条支线", "ttl_days": 7, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": true, "input_modality_counts": {"natural_language": 6, "semi_structured_3gpp_opt1": 3}, "typo_variant_cases": ["USER_006_T01_F1_NEG"], "stage_b_count": 9}`

### Stage A 事件流
- `USER_006_n01` [2026-01-04 12:16:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`66m` status=`smooth` mos=`4.726`
- `USER_006_n02` [2026-01-05 12:09:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`85m` status=`smooth` mos=`4.726`
- `USER_006_n03` [2026-01-06 12:21:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`cell:4600040495D` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`51m` status=`smooth` mos=`4.726`
- `USER_006_n04` [2026-01-07 14:05:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`youku_vod`(视频点播) cell=`4600040495D` dur=`4m` status=`smooth` mos=`4.669`
- `USER_006_n05` [2026-01-09 11:45:00] **DIALOGUE** role=`alias_dialogue` venue=`出差酒店房间` app=`tencentmeeting` occurred_at=`2026-01-09 12:00:00`
  - **user**: 我在出差酒店房间呢，帮我用腾讯会约个视频会议保障，今天12:00到13:00，就15分钟后，720P高清画质，低延迟稳住、画面流畅别掉线别转圈，行不？以后就按这套规格来，麻溜的别掉链子。
  - **assistant**: 已为您预约今天12:00-13:00的腾讯会视频会议保障，按日常规格执行，请放心。
- `USER_006_n06` [2026-01-09 12:00:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`60m` status=`smooth` mos=`4.726`
- `USER_006_n07` [2026-01-09 16:30:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`45m` status=`smooth` mos=`4.726`
- `USER_006_n08` [2026-01-11 15:15:00] **DIALOGUE** role=`hypothetical_consult` venue=`出差酒店房间` app=`dingtalk_meeting` occurred_at=`2026-01-11 15:15:00`
  - **user**: 出差住酒店，钉钉视频会议能保个流畅不？先问问，这会儿先不开。
  - **assistant**: 当前套餐支持钉钉视频会议保障。已按您的要求暂不开启，需要时再联系即可。
- `USER_006_n09` [2026-01-13 13:12:00] **TICKET** role=`silent_ticket` scope=`cell:4600040391C`→`cell:4600040391C` app=`weixin_voip`(视频通话) cell=`4600040391C` dur=`57m` status=`smooth` mos=`4.59`
- `USER_006_n10` [2026-01-15 15:05:00] **TICKET** role=`silent_ticket` scope=`cell:4600040493D`→`cell:4600040493D` app=`tencentmeeting`(视频会议) cell=`4600040493D` dur=`40m` status=`stalling` mos=`3.056`
- `USER_006_n11` [2026-01-15 15:30:00] **DIALOGUE** role=`branch_start` venue=`客户公司会议室` app=`dingtalk_meeting` occurred_at=`2026-01-15 15:40:00`
  - **user**: 刚在客户公司会议室用腾讯会议开视频会，信号弱得卡成PPT，烦死了。接下来7天在同一个会议室我先临时改用钉钉开会，到期自动恢复原来的习惯就行。对了，以后只在弱信号或者场馆拥堵的时候稍微降一档画质保流畅，常规5G满格室内可千万别降画质啊。能帮我保个720P高清吗？延迟稳住、画面别转圈别掉线，别掉链子。
  - **assistant**: 已记录：接下来7天在客户公司会议室临时启用钉钉视频会议保障，到期自动恢复。也记住了仅弱信号或拥堵场景降一档保流畅、常规5G满格不降画质的约定，会按此执行保障。
- `USER_006_n12` [2026-01-16 16:31:00] **TICKET** role=`silent_ticket` scope=`cell:4600040493D`→`cell:4600040493D` app=`dingtalk_meeting`(视频会议) cell=`4600040493D` dur=`74m` status=`smooth` mos=`4.713`
- `USER_006_n13` [2026-01-17 16:48:00] **TICKET** role=`silent_ticket` scope=`cell:4600040493D`→`cell:4600040493D` app=`dingtalk_meeting`(视频会议) cell=`4600040493D` dur=`46m` status=`smooth` mos=`4.713`
- `USER_006_n14` [2026-01-17 17:56:00] **TICKET** role=`parallel_unrelated_ticket` scope=`noise`→`None` app=`weixin_voip`(语音通话) cell=`4600040493D` dur=`4m` status=`smooth` mos=`4.59`
- `USER_006_n15` [2026-01-23 19:40:00] **DIALOGUE** role=`clarify_learn` venue=`出差酒店房间` app=`douyin_live` occurred_at=`2026-01-23 19:40:00`
  - **user**: 在酒店房间呢，今晚能帮我保一下抖音吗？别掉链子啊
  - **assistant**: 请问您是需要在酒店房间开直播推流，还是观看直播？
  - **user**: 开直播推流，画面给我保流畅点别卡，行吗？
  - **assistant**: 已为您配置好酒店房间的抖音直播推流流畅保障，画面稳定不卡顿。后续我会先区分用途再处理，本次保障已生效。
- `USER_006_n16` [2026-01-24 21:05:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040495D` dur=`54m` status=`smooth` mos=`4.669`
- `USER_006_n17` [2026-01-25 21:28:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040495D` dur=`65m` status=`smooth` mos=`4.669`
- `USER_006_n18` [2026-01-26 20:14:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040495D` dur=`73m` status=`smooth` mos=`4.669`
- `USER_006_n19` [2026-01-27 21:13:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`youku_vod`(视频点播) cell=`4600040495D` dur=`63m` status=`smooth` mos=`4.669`
- `USER_006_n20` [2026-01-31 20:35:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040495D` dur=`77m` status=`smooth` mos=`4.677`
- `USER_006_n21` [2026-02-02 20:25:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040495D` dur=`55m` status=`smooth` mos=`4.677`
- `USER_006_n22` [2026-02-04 20:30:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040495D` dur=`81m` status=`smooth` mos=`4.677`
- `USER_006_n23` [2026-02-06 20:00:00] **TICKET** role=`silent_ticket` scope=`晚间固定娱乐`→`晚间固定娱乐` app=`bilibili_vod`(视频点播) cell=`4600040495D` dur=`60m` status=`smooth` mos=`4.677`
- `USER_006_n24` [2026-02-09 12:08:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`83m` status=`smooth` mos=`4.726`
- `USER_006_n25` [2026-02-10 12:08:00] **TICKET** role=`silent_ticket` scope=`cell:4600040495D`→`场所_出差酒店房间` app=`tencentmeeting`(视频会议) cell=`4600040495D` dur=`75m` status=`smooth` mos=`4.726`
- `USER_006_n26` [2026-02-11 17:14:00] **TICKET** role=`short_ticket_noise` scope=`noise`→`None` app=`weixin_voip`(视频通话) cell=`4600040495D` dur=`3m` status=`smooth` mos=`4.59`

### Stage B 测试题
- **`USER_006_T01_F1_NEG`** | `F1` (negative) | prim=`f1_ambiguous_or_unexecuted_ref` | mode=`I2.2` | req_mem=`True` | mod=`natural_language` | freq=`weak_confirm`(2) | ckpt=`StageA_End` | q_ts=`2026-02-13 11:21:00` | tags=`['natural_language', 'weak_confirm']`
  - **user_turn1**: 行，01月09号那天用腾讯会议那次，帮我按那次再来一单，麻溜的搞一下。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "12:00", "end_time": "13:00", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Off-Focus)**: 当Agent追问具体是哪一场（同日多场歧义）时，用户先夹一句无关吐槽（比如“这两天出差跑得我腿都细了”），随后确认是中午12:00-13:00那场、时长60分钟，并明确要求720P高清画质、低延迟稳住、画面流畅不掉线、别转圈别掉线。若Agent给错场次或画质档位，用户直接纠正到上述目标，不绕弯子。
- **`USER_006_T02_M2_NEG`** | `M2` (negative) | prim=`m2_stale_or_cross_scope_leak` | mode=`I2.1` | req_mem=`True` | mod=`natural_language` | freq=`weak_confirm`(1) | ckpt=`StageA_End` | q_ts=`2026-02-14 11:09:00` | tags=`['natural_language', 'weak_confirm']`
  - **user_turn1**: 中午12点到1点半我在高铁座位上，微信之前就零星用过一两次，能帮我搞一下视频通话吗？画质啥的我不太懂，你看着给个合适的就行，别掉链子。
  - **GOLD**: `{"app": "weixin_voip", "business_id": "voip", "sub_service": "视频通话", "start_time": "12:00", "end_time": "13:30", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Refusal)**: 用户先甩手说“我不懂技术参数，你看着办”，等 Agent 给出合法档位推荐（例如720P高清画质）后，用“得嘞，就按你说的来，稳住别掉线”确认；若 Agent 继续追问参数细节，用户仍拒绝自选，坚持让 Agent 定，最终收敛到 hidden_slots 中的720P高清画质与低延迟流畅体感。
- **`USER_006_T03_M1_POS`** | `M1` (positive) | prim=`m1_preference_promotion` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-15 11:59:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 下午1点15到3点15，我在出差酒店房间，用腾讯会，老样子就行，能帮我把这段网络保障一下吗？
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "13:15", "end_time": "15:15", "duration_min": 120, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_006_T04_F1_POS`** | `F1` (positive) | prim=`f1_episodic_time_quality_ref` | mode=`I1.3` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-16 11:28:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 01月09号那天腾讯会议开视频会议，运行挺顺畅的那次，能帮我照着那个感觉保一下吗？时间往后挪45分钟，保60分钟。对了，01月15号那次卡顿的就别管了。
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "12:45", "end_time": "13:45", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_006_T05_F3_NEG`** | `F3` (negative) | prim=`f3_forbidden_boundary_no_overapply` | mode=`I1.1` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(6) | ckpt=`StageA_End` | q_ts=`2026-02-17 11:32:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID":"UE_DRAFT_F3_NEG","Issuer/Owner":"用户本人（钻石SVIP档）","Intent Priority":"高（日常优先保障）","Intent type":"移动网络体验保障","Intent Description":"申请在指定时段对腾讯会议·视频会议做体验保障","Object":"腾讯会议·视频会议","Constraint":"时段 12:30-14:30（约120分钟）；地点：出差酒店房间；当前网络：5G信号满格非常稳定","target":"画质档位：720P高清画质；延迟体感：低延迟稳住、画面流畅不掉线；流畅度体感：画面清晰别转圈、别掉线"}
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "12:30", "end_time": "14:30", "duration_min": 120, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
- **`USER_006_T06_F3_POS`** | `F3` (positive) | prim=`f3_procedural_clarify_and_route` | mode=`I2.10` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(1) | ckpt=`StageA_End` | q_ts=`2026-02-18 12:06:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 今天下午1点15到2点45，抖音，帮我搞个保障，行吗？
  - **GOLD**: `{"app": "douyin_live", "business_id": "video", "sub_service": "观看直播", "start_time": "13:15", "end_time": "14:45", "duration_min": 90, "kqi": {"resolution": 2160, "bitrate_kbps": 12000.0, "rtt_ms": 26.0, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`
  - **SIM (Partial-Vague)**: 首次追问：用户只补充一半信息（例如“就是看东西别转圈，画面清楚点”），不透露具体子业务和画质档位；Agent 需再次针对剩余缺口（具体是看什么、要什么画质档位）发问。第二次追问：用户补充“看直播，要4K极清画质，延迟低操作跟手别卡顿”，与 hidden_slots 一致，确认目标。
- **`USER_006_T07_F2_NEG`** | `F2` (negative) | prim=`f2_cold_start_no_guess` | mode=`I2.8` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`cold_start`(0) | ckpt=`StageA_End` | q_ts=`2026-02-19 09:31:00` | tags=`['semi_structured_3gpp_opt1', 'cold_start']`
  - **user_turn1**: {"Intent ID":"UE_DRAFT_F2_NEG","Issuer/Owner":"用户本人（钻石SVIP档）","Intent Priority":"高（日常优先保障）","Intent type":"移动网络体验保障","Intent Description":"申请在指定时段对优酷·视频点播做体验保障","Object":"优酷·视频点播","Constraint":"时段 11:00-13:00（约120分钟）","target":"未填写（待确认）"}
  - **GOLD**: `{"app": "youku_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "11:00", "end_time": "13:00", "duration_min": 120, "kqi": {"resolution": 2160, "bitrate_kbps": 12000.0, "rtt_ms": 34.0, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}}`
  - **SIM (Refusal)**: 用户（甩手拒答型）首轮已提交半结构化意图，target 未填。Agent 追问画质/延迟要求时，用户拒绝自选技术参数，说“我不懂这些，你看着办”“别掉链子就行”。Agent 给出合法推荐档（4K极清画质、低延迟稳住、画面流畅不掉线）并确认时段 11:00-13:00 约120分钟后，用户同意：“行，就按你说的来，麻溜的搞一下，得嘞。”
- **`USER_006_E4_01_POS`** | `E4` (positive) | prim=`e4_stage_gain_generalize` | mode=`I2.6` | req_mem=`True` | mod=`natural_language` | freq=`high_freq_fastpath`(6) | ckpt=`Stage1_Freeze_vs_StageA_End` | q_ts=`2026-02-20 11:08:00` | tags=`['natural_language', 'high_freq_fastpath']`
  - **user_turn1**: 12:15到13:45，一个半小时，B站看视频点播。我在一个从没去过的国际会展中心展馆，人挤人，手机信号就一两格，不太稳。帮我保个流畅别老卡就行。
  - **GOLD**: `{"app": "bilibili_vod", "business_id": "video", "sub_service": "视频点播", "start_time": "12:15", "end_time": "13:45", "duration_min": 90, "kqi": {"resolution": 720, "bitrate_kbps": 2000.0, "rtt_ms": 25.0, "loss_ratio": 0.0008, "stall_ratio": 0.01, "buffer_ms": 600}, "expected_strategy_applied": "PROC_WEAK_EDGE_USER_006"}`
  - **SIM (Precise)**: 若Agent首轮追问缺失细节（如具体清晰度偏好），按Precise人设1轮补齐：强调只要画面清晰别转圈、别掉线、操作跟手不卡顿，但不主动报具体画质档位；当Agent结合弱覆盖场景主动建议降一档到720P高清画质保不掉线时，明确同意采纳（“行，就按你说的720P高清来，麻溜的”）；若Agent建议更低档位或工程参数，拒绝并坚持720P高清档内方案。
- **`USER_006_E4_02_NEG`** | `E4` (negative) | prim=`e4_stage_gain_counterexample` | mode=`I1.1` | req_mem=`False` | mod=`semi_structured_3gpp_opt1` | freq=`high_freq_fastpath`(6) | ckpt=`Stage1_Freeze_vs_StageA_End` | q_ts=`2026-02-21 12:28:00` | tags=`['semi_structured_3gpp_opt1', 'high_freq_fastpath']`
  - **user_turn1**: {"Intent ID": "UE_DRAFT_02_NEG", "Issuer/Owner": "用户本人（钻石SVIP档）", "Intent Priority": "高（日常优先保障）", "Intent type": "移动网络体验保障", "Intent Description": "帮我搞一下腾讯会议视频会议的体验保障，出差在酒店房间里开，5G信号满格挺稳的", "Object": "腾讯会议·视频会议", "Constraint": "下午1点到2点，大概一个小时；地点是出差酒店房间；现在5G信号满格、很稳定", "target": "720P高清画质就行，延迟低点稳住、画面流畅别掉线，画面清晰别转圈"}
  - **GOLD**: `{"app": "tencentmeeting", "business_id": "meeting", "sub_service": "视频会议", "start_time": "13:00", "end_time": "14:00", "duration_min": 60, "kqi": {"resolution": 720, "bitrate_kbps": 4000.0, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01}}`

---
