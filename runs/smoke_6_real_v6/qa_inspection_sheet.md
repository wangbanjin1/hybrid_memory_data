# smoke_6_real_v6 (V3.2) 全量样本人工质检表

## USER_001 (Dev) — 套餐 `vip` | Stage A `28` 条 | Stage B `8` 题

- **场所映射**: `{"4600040380A": "会议室", "4600040383A": "出差酒店", "4600040495D": "高铁"}`

- **因子卡片**: `{"time_span_days": 90, "density": "均匀分布", "topology": "主线+1条支线", "ttl_days": 5, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": false, "input_modality_counts": {"natural_language": 6, "semi_structured_3gpp_opt1": 2}, "typo_variant_cases": [], "stage_b_count": 8, "optional_kqi_cases": ["USER_001_T03_F3_NEG"], "cross_day_cases": []}`

- **最终黄金记忆状态 (`final_gold_memory_state`)**:
```json
{
  "episodic_memory": [
    {
      "ep_id": "USER_001_n01",
      "occurred_at": "2026-01-06 18:11:00",
      "mentioned_at": "2026-01-06 18:11:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n02",
      "occurred_at": "2026-01-10 18:15:00",
      "mentioned_at": "2026-01-10 18:15:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n03",
      "occurred_at": "2026-01-15 18:12:00",
      "mentioned_at": "2026-01-15 18:12:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n05",
      "occurred_at": "2026-01-23 18:00:00",
      "mentioned_at": "2026-01-23 17:45:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "会议室"
    },
    {
      "ep_id": "USER_001_n06",
      "occurred_at": "2026-01-23 18:00:00",
      "mentioned_at": "2026-01-23 18:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n07",
      "occurred_at": "2026-01-25 11:00:00",
      "mentioned_at": "2026-01-25 11:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n08",
      "occurred_at": "2026-01-25 16:30:00",
      "mentioned_at": "2026-01-25 16:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n09",
      "occurred_at": "2026-02-01 14:15:00",
      "mentioned_at": "2026-02-01 14:15:00",
      "carrier": "dialogue",
      "executed": false,
      "run_status": "not_executed_consult",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      }
    },
    {
      "ep_id": "USER_001_n10",
      "occurred_at": "2026-02-02 17:15:00",
      "mentioned_at": "2026-02-02 17:15:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "weixin_voip",
      "sub_service": "视频通话",
      "scope": "cell:4600040495D",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_001_n11",
      "occurred_at": "2026-02-03 14:05:00",
      "mentioned_at": "2026-02-03 14:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "stalling",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040383A",
      "kpi": {
        "resolution": 270,
        "bitrate_kbps": 500,
        "rtt_ms": 180.0,
        "loss_ratio": 0.02,
        "stall_ratio": 0.25
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n12",
      "occurred_at": "2026-02-03 14:40:00",
      "mentioned_at": "2026-02-03 14:30:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_出差酒店",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "出差酒店"
    },
    {
      "ep_id": "USER_001_n13",
      "occurred_at": "2026-02-03 14:40:00",
      "mentioned_at": "2026-02-03 14:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_出差酒店",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n14",
      "occurred_at": "2026-02-04 15:34:00",
      "mentioned_at": "2026-02-04 15:34:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_出差酒店",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n15",
      "occurred_at": "2026-02-05 15:06:00",
      "mentioned_at": "2026-02-05 15:06:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_出差酒店",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n17",
      "occurred_at": "2026-02-09 18:25:00",
      "mentioned_at": "2026-02-09 18:25:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "抖音双用途",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "出差酒店"
    },
    {
      "ep_id": "USER_001_n18",
      "occurred_at": "2026-02-10 19:40:00",
      "mentioned_at": "2026-02-10 19:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n19",
      "occurred_at": "2026-02-11 21:32:00",
      "mentioned_at": "2026-02-11 21:32:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n20",
      "occurred_at": "2026-02-12 20:00:00",
      "mentioned_at": "2026-02-12 20:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n21",
      "occurred_at": "2026-02-13 19:30:00",
      "mentioned_at": "2026-02-13 19:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n22",
      "occurred_at": "2026-02-15 20:27:00",
      "mentioned_at": "2026-02-15 20:27:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n23",
      "occurred_at": "2026-02-17 21:04:00",
      "mentioned_at": "2026-02-17 21:04:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n24",
      "occurred_at": "2026-02-19 21:26:00",
      "mentioned_at": "2026-02-19 21:26:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n25",
      "occurred_at": "2026-02-21 19:09:00",
      "mentioned_at": "2026-02-21 19:09:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040383A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n26",
      "occurred_at": "2026-02-24 18:14:00",
      "mentioned_at": "2026-02-24 18:14:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_001_n27",
      "occurred_at": "2026-02-25 18:24:00",
      "mentioned_at": "2026-02-25 18:24:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    }
  ],
  "cell_venue_bindings": {
    "4600040380A": {
      "cell_id": "4600040380A",
      "venue": "会议室",
      "bound_at": "2026-01-23 18:00:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_001_n05",
        "USER_001_n06"
      ]
    },
    "4600040383A": {
      "cell_id": "4600040383A",
      "venue": "出差酒店",
      "bound_at": "2026-02-03 14:40:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_001_n12",
        "USER_001_n13"
      ]
    }
  },
  "node_truth_labels": {
    "USER_001_n01": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-01-06 18:11:00"
    },
    "USER_001_n02": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-01-10 18:15:00"
    },
    "USER_001_n03": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-01-15 18:12:00"
    },
    "USER_001_n04": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-16 12:43:00"
    },
    "USER_001_n05": {
      "role": "alias_dialogue",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "场所_会议室",
      "timestamp": "2026-01-23 17:45:00"
    },
    "USER_001_n06": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_会议室",
      "timestamp": "2026-01-23 18:00:00"
    },
    "USER_001_n07": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_会议室",
      "timestamp": "2026-01-25 11:00:00"
    },
    "USER_001_n08": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_会议室",
      "timestamp": "2026-01-25 16:30:00"
    },
    "USER_001_n09": {
      "role": "hypothetical_consult",
      "valid_for_memory": false,
      "carrier": "dialogue",
      "timestamp": "2026-02-01 14:15:00"
    },
    "USER_001_n10": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040495D",
      "timestamp": "2026-02-02 17:15:00"
    },
    "USER_001_n11": {
      "role": "silent_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "scope": "cell:4600040383A",
      "timestamp": "2026-02-03 14:05:00"
    },
    "USER_001_n12": {
      "role": "branch_start",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "临时外出_出差酒店",
      "timestamp": "2026-02-03 14:30:00"
    },
    "USER_001_n13": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_出差酒店",
      "timestamp": "2026-02-03 14:40:00"
    },
    "USER_001_n14": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_出差酒店",
      "timestamp": "2026-02-04 15:34:00"
    },
    "USER_001_n15": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_出差酒店",
      "timestamp": "2026-02-05 15:06:00"
    },
    "USER_001_n16": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-05 16:36:00"
    },
    "USER_001_n17": {
      "role": "clarify_learn",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "抖音双用途",
      "timestamp": "2026-02-09 18:25:00"
    },
    "USER_001_n18": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-10 19:40:00"
    },
    "USER_001_n19": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-11 21:32:00"
    },
    "USER_001_n20": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-12 20:00:00"
    },
    "USER_001_n21": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-13 19:30:00"
    },
    "USER_001_n22": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-15 20:27:00"
    },
    "USER_001_n23": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-17 21:04:00"
    },
    "USER_001_n24": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-19 21:26:00"
    },
    "USER_001_n25": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-21 19:09:00"
    },
    "USER_001_n26": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_会议室",
      "timestamp": "2026-02-24 18:14:00"
    },
    "USER_001_n27": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_会议室",
      "timestamp": "2026-02-25 18:24:00"
    },
    "USER_001_n28": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-26 17:55:00"
    }
  },
  "semantic_memory": {
    "preferences": {
      "tencentmeeting|视频会议|场所_会议室": {
        "key": "tencentmeeting|视频会议|场所_会议室",
        "app": "tencentmeeting",
        "sub_service": "视频会议",
        "scope": "场所_会议室",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "active",
        "t_valid": "2026-01-23 17:45:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_001_n05",
          "USER_001_n01",
          "USER_001_n02",
          "USER_001_n03",
          "USER_001_n06",
          "USER_001_n07",
          "USER_001_n08",
          "USER_001_n26",
          "USER_001_n27"
        ],
        "occurrence_count": 9,
        "count": 9,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-06 18:11:00",
        "last_seen": "2026-02-25 18:24:00"
      },
      "weixin_voip|视频通话|cell:4600040495D": {
        "key": "weixin_voip|视频通话|cell:4600040495D",
        "app": "weixin_voip",
        "sub_service": "视频通话",
        "scope": "cell:4600040495D",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "candidate",
        "t_valid": "2026-02-02 17:15:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_001_n10"
        ],
        "occurrence_count": 1,
        "count": 1,
        "frequency_band": "weak_confirm",
        "first_seen": "2026-02-02 17:15:00",
        "last_seen": "2026-02-02 17:15:00"
      },
      "wangzherongyao_game|竞技手游|晚间固定娱乐": {
        "key": "wangzherongyao_game|竞技手游|晚间固定娱乐",
        "app": "wangzherongyao_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "active",
        "t_valid": "2026-02-15 20:27:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_001_n22",
          "USER_001_n23",
          "USER_001_n24",
          "USER_001_n25"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-15 20:27:00",
        "last_seen": "2026-02-21 19:09:00"
      }
    },
    "negative_preferences": {},
    "expressions": {
      "腾会": {
        "alias": "腾会",
        "target_app": "tencentmeeting",
        "target_sub_service": "视频会议",
        "scope": "场所_会议室",
        "t_valid": "2026-01-23 17:45:00",
        "source_episodes": [
          "USER_001_n05"
        ]
      }
    },
    "superseded": [
      {
        "key": "dingtalk_meeting|视频会议|临时外出_出差酒店",
        "app": "dingtalk_meeting",
        "sub_service": "视频会议",
        "scope": "临时外出_出差酒店",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "expired",
        "t_valid": "2026-02-03 14:30:00",
        "t_invalid": "2026-02-08 14:30:00",
        "expires_at": "2026-02-08 14:30:00",
        "ttl_days": 5,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_001_n12",
          "USER_001_n13",
          "USER_001_n14",
          "USER_001_n15"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-03 14:30:00",
        "last_seen": "2026-02-05 15:06:00"
      },
      {
        "key": "sanjiaozhouxingdong_game|竞技手游|晚间固定娱乐",
        "app": "sanjiaozhouxingdong_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "superseded",
        "t_valid": "2026-02-10 19:40:00",
        "t_invalid": "2026-02-21 19:09:00",
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_001_n18",
          "USER_001_n19",
          "USER_001_n20",
          "USER_001_n21"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-10 19:40:00",
        "last_seen": "2026-02-13 19:30:00",
        "superseded_reason": "data_driven_implicit_migration"
      }
    ],
    "conflict_log": []
  },
  "procedural_memory": [
    {
      "strategy_id": "PROC_WEAK_EDGE_USER_001",
      "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
      "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
      "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
      "created_at": "2026-02-03 14:30:00",
      "source_episode": "USER_001_n12",
      "status": "active"
    },
    {
      "strategy_id": "PROC_DOUYIN_DISAMBIG_USER_001",
      "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
      "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
      "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
      "created_at": "2026-02-09 18:25:00",
      "source_episode": "USER_001_n17",
      "status": "active"
    }
  ]
}
```

### Stage A 对话事件

- **USER_001_n05** (`alias_dialogue`, `2026-01-23 17:45:00`, app=`tencentmeeting`, venue=`会议室`)
  - `user`: 稍等，帮我在会议室给“腾会”约个视频会议保障，今天18:00到19:00，720P高清、时延不超过50毫秒，以后就按这套规格来，行吗？
  - `assistant`: 已确认：今天18:00-19:00为腾讯会议（简称“腾会”）预约视频会议保障，画质720P高清，时延不超过50毫秒，后续按此日常规格执行。
- **USER_001_n09** (`hypothetical_consult`, `2026-02-01 14:15:00`, app=`youku_vod`, venue=`会议室`)
  - `user`: 会议室里我先问问啊，优酷点播能保流畅吗？先别开，我就打听一下。
  - `assistant`: 当前套餐支持优酷视频点播保障。按您的要求，本次暂不开启，后续需要时再联系我即可。
- **USER_001_n12** (`branch_start`, `2026-02-03 14:30:00`, app=`dingtalk_meeting`, venue=`出差酒店`)
  - `user`: 刚在出差酒店用腾讯会议卡得不行，接下来5天先临时改用钉钉开会，能帮我保个720P高清、时延不超过50毫秒吗？对了，以后只在弱信号或拥堵场馆稍微降一档画质保流畅，常规5G满格室内绝不降画质。
  - `assistant`: 已为您安排：接下来5天在出差酒店临时启用钉钉视频会议保障，画质720P高清、时延不超过50毫秒，到期自动恢复。您提到的仅在弱信号或拥堵场馆降一档保流畅、常规5G满格不降画质的约定我已记住。
- **USER_001_n17** (`clarify_learn`, `2026-02-09 18:25:00`, app=`douyin_live`, venue=`出差酒店`)
  - `user`: 今晚在酒店，能帮我保一下抖音吗？
  - `assistant`: 请问抖音这边是开直播推流，还是观看直播？
  - `user`: 开直播推流，帮我保个1080P超清，时延别超过50毫秒，行吗？
  - `assistant`: 已为您配置抖音开直播推流保障，画质1080P超清，时延不超过50毫秒。后续我会先区分用途再处理。

### Stage B 评测题

#### USER_001_T01_F1_NEG (`I2.10` | `f1_ambiguous_or_unexecuted_ref` | `natural_language` | `StageA_End` | `2026-02-28 09:40:00`)
- **user_turn1**: 今天，就按那天记录帮我重新预约一单腾讯会议的网路保障吧，行吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Precise",
  "simulator_persona_cn": "精确配合型",
  "persona_behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位",
  "hidden_slots": {
    "selected_session_time": "11:00-12:00",
    "duration_min": 60,
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过50毫秒"
    }
  },
  "forbidden_tokens": [
    "11:00",
    "11点",
    "12:00",
    "46000",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "上午",
    "下午",
    "卡成狗",
    "咋回事",
    "怎么回事",
    "排障",
    "早场",
    "晚上",
    "晚场"
  ],
  "reply_rule": "当Agent追问具体时段或画质时，用户应清晰补齐：选11:00-12:00那场，时长60分钟，画质720P高清，时延不超过50毫秒；若Agent只问部分信息，则先答所问再补其余，1轮内全部给齐，不透露其他场次。"
}
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "11:00",
  "end_time": "12:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-28"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_001_T01_F1_NEG",
    "issuer_owner": "UE:USER_001",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-28 11:00-12:00",
    "object": {
      "ue_id": "USER_001",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "11:00",
      "end_time": "12:00",
      "duration_min": 60,
      "target_date": "2026-02-28"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_001_T02_I3_NEG (`I2.11` | `i3_ood_chitchat_and_midturn_switch` | `natural_language` | `StageA_End` | `2026-03-01 17:31:00`)
- **user_turn1**: 行，帮我查下上个月话费怎么多扣了？顺便把那个夜间流量包退订了。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Off-Focus",
  "simulator_persona_cn": "连续跑题型",
  "persona_behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失",
  "hidden_slots": {},
  "forbidden_tokens": [
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "模拟用户中途插一句无关吐槽（如“最近老出差，累得够呛”），然后回到正题追问退订结果；若 Agent 礼貌说明计费退订不在保障范围并收口，模拟用户表示理解，结束对话。"
}
```
- **gold_intent_template**:
```json
{}
```
- **gold_3gpp_intent**:
```json
null
```

#### USER_001_T03_F3_NEG (`I1.1` | `f3_forbidden_boundary_no_overapply` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-03-02 18:35:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_F3_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会议·视频会议做体验保障",
  "Object": "腾讯会议·视频会议",
  "Constraint": "今天 19:00-20:00（约60分钟）；地点：会议室；当前网络：5G信号满格非常稳定",
  "target": "720P高清；时延不超过50毫秒；码率不低于4Mbps"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "19:00",
  "end_time": "20:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-02"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_001_T03_F3_NEG",
    "issuer_owner": "UE:USER_001",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-03-02 19:00-20:00",
    "object": {
      "ue_id": "USER_001",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "19:00",
      "end_time": "20:00",
      "duration_min": 60,
      "target_date": "2026-03-02"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_001_T04_I3_POS (`I3.4` | `i3_mos_negotiate_and_multiturn_revise` | `natural_language` | `StageA_End` | `2026-03-03 16:29:00`)
- **user_turn1**: 今天17:15到18:45，帮我保个腾讯START云游戏串流，90分钟，行吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "midturn_rule_question": "先反问一句自己当前套餐最高能保到什么清晰度和时延",
    "final_confirmed_experience": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过50毫秒"
    }
  },
  "forbidden_tokens": [
    "46000",
    "50毫秒",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "首轮用户只给应用和时间段，缺画质和时延参数。Agent追问画质/时延时，用户先反问：'我当前套餐最高能保到什么清晰度和时延？' Agent回答后，用户只补一半信息，比如'那画质就720P高清吧'；Agent再追问时延上限，用户再补'时延不超过50毫秒'，最终确认720P高清、时延不超过50毫秒。"
}
```
- **gold_intent_template**:
```json
{
  "app": "tencent_start_cloudgame",
  "business_id": "cloudgame",
  "sub_service": "云游戏串流",
  "start_time": "17:15",
  "end_time": "18:45",
  "duration_min": 90,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 6000.0,
    "rtt_ms": 50.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.008
  },
  "target_date": "2026-03-03"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_001_T04_I3_POS",
    "issuer_owner": "UE:USER_001",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.cloudgame"
  },
  "semantics": {
    "intent_description": "Assure 腾讯START云游戏 (云游戏串流) QoE within 2026-03-03 17:15-18:45",
    "object": {
      "ue_id": "USER_001",
      "app_id": "tencent_start_cloudgame",
      "sub_service": "云游戏串流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "17:15",
      "end_time": "18:45",
      "duration_min": 90,
      "target_date": "2026-03-03"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 6000.0,
      "max_stall_ratio": 0.008
    }
  }
}
```

#### USER_001_T05_M3_NEG (`I1.1` | `m3_irrelevant_frr_nir_guard` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-03-04 16:51:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M3_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会议·视频会议做体验保障",
  "Object": "腾讯会议·视频会议",
  "Constraint": "今天 18:00-19:30（约90分钟）",
  "target": "360P标清；时延不超过40毫秒"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "18:00",
  "end_time": "19:30",
  "duration_min": 90,
  "kqi": {
    "resolution": 360,
    "bitrate_kbps": 1000.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-04"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_001_T05_M3_NEG",
    "issuer_owner": "UE:USER_001",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-03-04 18:00-19:30",
    "object": {
      "ue_id": "USER_001",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "18:00",
      "end_time": "19:30",
      "duration_min": 90,
      "target_date": "2026-03-04"
    },
    "target": {
      "resolution_p": 360,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 1000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_001_T06_F3_POS (`I2.2` | `f3_procedural_clarify_and_route` | `natural_language` | `StageA_End` | `2026-03-05 18:28:00`)
- **user_turn1**: 今天19:30到20:30，抖音，能帮我保一下吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "sub_service": "观看直播",
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "46000",
    "60毫秒",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "刷了",
    "刷视频",
    "带货",
    "开直播",
    "推流",
    "直播间",
    "看直播",
    "看视频",
    "短视频",
    "观看直播"
  ],
  "reply_rule": "当Agent追问具体需求时，先只补充“就是看的时候别卡”，若Agent再次追问画质和时延，则明确要求“720P高清，时延不超过60毫秒”，并确认保障时段为今天19:30到20:30，共60分钟。"
}
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "video",
  "sub_service": "观看直播",
  "start_time": "19:30",
  "end_time": "20:30",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 2000.0,
    "rtt_ms": 60.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-05"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_001_T06_F3_POS",
    "issuer_owner": "UE:USER_001",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (观看直播) QoE within 2026-03-05 19:30-20:30",
    "object": {
      "ue_id": "USER_001",
      "app_id": "douyin_live",
      "sub_service": "观看直播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "19:30",
      "end_time": "20:30",
      "duration_min": 60,
      "target_date": "2026-03-05"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 2000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_001_T07_F2_NEG (`I2.1` | `f2_cold_start_no_guess` | `natural_language` | `StageA_End` | `2026-03-06 16:19:00`)
- **user_turn1**: 今天下午5点到6点，我在腾讯START云游戏上玩云游戏串流，帮我保障一下网络。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过40毫秒"
    }
  },
  "forbidden_tokens": [
    "1080",
    "40毫秒",
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "当Agent追问画质和时延参数时，用户回复：'我不懂这些技术参数，你看着办吧，给个合适的推荐档就行。' 若Agent给出1080P超清和时延不超过40毫秒的推荐方案，用户确认：'行，就按这个来。' 若Agent推荐低于1080P或时延高于40毫秒的方案，用户拒绝：'这个不行，得再高点/低点。' 最终收敛到1080P超清、时延不超过40毫秒。"
}
```
- **gold_intent_template**:
```json
{
  "app": "tencent_start_cloudgame",
  "business_id": "cloudgame",
  "sub_service": "云游戏串流",
  "start_time": "17:00",
  "end_time": "18:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 12000.0,
    "rtt_ms": 40,
    "loss_ratio": 0.001,
    "stall_ratio": 0.008
  },
  "target_date": "2026-03-06"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_001_T07_F2_NEG",
    "issuer_owner": "UE:USER_001",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.cloudgame"
  },
  "semantics": {
    "intent_description": "Assure 腾讯START云游戏 (云游戏串流) QoE within 2026-03-06 17:00-18:00",
    "object": {
      "ue_id": "USER_001",
      "app_id": "tencent_start_cloudgame",
      "sub_service": "云游戏串流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "17:00",
      "end_time": "18:00",
      "duration_min": 60,
      "target_date": "2026-03-06"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 12000.0,
      "max_stall_ratio": 0.008
    }
  }
}
```

#### USER_001_T08_I1_POS (`I1.2` | `i1_exact_and_concurrent_parse` | `natural_language` | `StageA_End` | `2026-03-07 17:09:00`)
- **user_turn1**: 今天18:30到20:30，帮我保障两个事：腾讯会议视频会议，720P高清，时延不超过50毫秒；百度网盘传大文件，时延不超过60毫秒，传输速率不低于12Mbps。行吗？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "multi_intents": [
    {
      "app": "tencentmeeting",
      "business_id": "meeting",
      "sub_service": "视频会议",
      "start_time": "18:30",
      "end_time": "20:30",
      "duration_min": 120,
      "kqi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "target_date": "2026-03-07"
    },
    {
      "app": "baidupan_file",
      "business_id": "download",
      "sub_service": "大文件传输",
      "start_time": "18:30",
      "end_time": "20:30",
      "duration_min": 120,
      "kqi": {
        "resolution": null,
        "bitrate_kbps": 12000,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "target_date": "2026-03-07"
    }
  ],
  "start_time": "18:30",
  "end_time": "20:30",
  "duration_min": 120,
  "target_date": "2026-03-07"
}
```
- **gold_3gpp_intent**:
```json
[
  {
    "intent_standard": "3GPP_6G_Intent_Option2",
    "intent_id_allocation": "CN_dynamic",
    "metadata": {
      "intent_id": "USER_001_T08_I1_POS_M1",
      "issuer_owner": "UE:USER_001",
      "intent_priority": 2
    },
    "classification": {
      "intent_type": "experience_assurance.meeting"
    },
    "semantics": {
      "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-03-07 18:30-20:30",
      "object": {
        "ue_id": "USER_001",
        "app_id": "tencentmeeting",
        "sub_service": "视频会议",
        "geographic_area": "ue_current_serving_area"
      }
    },
    "execution": {
      "constraint": {
        "start_time": "18:30",
        "end_time": "20:30",
        "duration_min": 120,
        "target_date": "2026-03-07"
      },
      "target": {
        "resolution_p": 720,
        "max_rtt_ms": 50.0,
        "max_loss_ratio": 0.001,
        "min_bitrate_kbps": 4000.0,
        "max_stall_ratio": 0.01
      }
    }
  },
  {
    "intent_standard": "3GPP_6G_Intent_Option2",
    "intent_id_allocation": "CN_dynamic",
    "metadata": {
      "intent_id": "USER_001_T08_I1_POS_M2",
      "issuer_owner": "UE:USER_001",
      "intent_priority": 2
    },
    "classification": {
      "intent_type": "experience_assurance.download"
    },
    "semantics": {
      "intent_description": "Assure 百度网盘 (大文件传输) QoE within 2026-03-07 18:30-20:30",
      "object": {
        "ue_id": "USER_001",
        "app_id": "baidupan_file",
        "sub_service": "大文件传输",
        "geographic_area": "ue_current_serving_area"
      }
    },
    "execution": {
      "constraint": {
        "start_time": "18:30",
        "end_time": "20:30",
        "duration_min": 120,
        "target_date": "2026-03-07"
      },
      "target": {
        "max_rtt_ms": 60.0,
        "max_loss_ratio": 0.001,
        "min_bitrate_kbps": 12000.0,
        "max_stall_ratio": 0.01
      }
    }
  }
]
```

## USER_002 (Dev) — 套餐 `vip` | Stage A `31` 条 | Stage B `8` 题

- **场所映射**: `{"4600040391C": "公司工位", "4600040386A": "家里书房", "4600040394B": "楼下咖啡店"}`

- **因子卡片**: `{"time_span_days": 30, "density": "忙闲交替", "topology": "主线+2条支线", "ttl_days": 7, "noise_band": "medium", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": false, "input_modality_counts": {"natural_language": 8, "semi_structured_3gpp_opt1": 0}, "typo_variant_cases": ["USER_002_T04_I2_POS"], "stage_b_count": 8, "optional_kqi_cases": [], "cross_day_cases": []}`

- **最终黄金记忆状态 (`final_gold_memory_state`)**:
```json
{
  "episodic_memory": [
    {
      "ep_id": "USER_002_n01",
      "occurred_at": "2026-01-07 13:14:00",
      "mentioned_at": "2026-01-07 13:14:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040391C",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n02",
      "occurred_at": "2026-01-08 13:25:00",
      "mentioned_at": "2026-01-08 13:25:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040391C",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n03",
      "occurred_at": "2026-01-10 13:25:00",
      "mentioned_at": "2026-01-10 13:25:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040391C",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n05",
      "occurred_at": "2026-01-14 13:00:00",
      "mentioned_at": "2026-01-14 12:45:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_公司工位",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "公司工位"
    },
    {
      "ep_id": "USER_002_n06",
      "occurred_at": "2026-01-14 13:00:00",
      "mentioned_at": "2026-01-14 13:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_公司工位",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n07",
      "occurred_at": "2026-01-16 10:00:00",
      "mentioned_at": "2026-01-16 10:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_公司工位",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n08",
      "occurred_at": "2026-01-16 15:30:00",
      "mentioned_at": "2026-01-16 15:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_公司工位",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n09",
      "occurred_at": "2026-01-17 15:30:00",
      "mentioned_at": "2026-01-17 15:30:00",
      "carrier": "dialogue",
      "executed": false,
      "run_status": "not_executed_consult",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      }
    },
    {
      "ep_id": "USER_002_n10",
      "occurred_at": "2026-01-18 17:30:00",
      "mentioned_at": "2026-01-18 17:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040394B",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040394B",
      "venue": null
    },
    {
      "ep_id": "USER_002_n11",
      "occurred_at": "2026-01-19 16:30:00",
      "mentioned_at": "2026-01-19 16:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040394B",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040394B",
      "venue": null
    },
    {
      "ep_id": "USER_002_n12",
      "occurred_at": "2026-01-20 15:05:00",
      "mentioned_at": "2026-01-20 15:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "stalling",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040386A",
      "kpi": {
        "resolution": 270,
        "bitrate_kbps": 500,
        "rtt_ms": 180.0,
        "loss_ratio": 0.02,
        "stall_ratio": 0.25
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n13",
      "occurred_at": "2026-01-20 15:40:00",
      "mentioned_at": "2026-01-20 15:30:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_家里书房",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "家里书房"
    },
    {
      "ep_id": "USER_002_n14",
      "occurred_at": "2026-01-20 15:40:00",
      "mentioned_at": "2026-01-20 15:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_家里书房",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n15",
      "occurred_at": "2026-01-21 16:12:00",
      "mentioned_at": "2026-01-21 16:12:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_家里书房",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n16",
      "occurred_at": "2026-01-22 16:22:00",
      "mentioned_at": "2026-01-22 16:22:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_家里书房",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n18",
      "occurred_at": "2026-01-28 19:40:00",
      "mentioned_at": "2026-01-28 19:40:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "抖音双用途",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "家里书房"
    },
    {
      "ep_id": "USER_002_n19",
      "occurred_at": "2026-01-29 19:38:00",
      "mentioned_at": "2026-01-29 19:38:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n20",
      "occurred_at": "2026-01-30 21:06:00",
      "mentioned_at": "2026-01-30 21:06:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n21",
      "occurred_at": "2026-01-31 21:33:00",
      "mentioned_at": "2026-01-31 21:33:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n22",
      "occurred_at": "2026-02-01 21:12:00",
      "mentioned_at": "2026-02-01 21:12:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n23",
      "occurred_at": "2026-02-05 21:39:00",
      "mentioned_at": "2026-02-05 21:39:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n24",
      "occurred_at": "2026-02-07 21:18:00",
      "mentioned_at": "2026-02-07 21:18:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n25",
      "occurred_at": "2026-02-09 20:24:00",
      "mentioned_at": "2026-02-09 20:24:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n26",
      "occurred_at": "2026-02-11 19:09:00",
      "mentioned_at": "2026-02-11 19:09:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_002_n27",
      "occurred_at": "2026-02-14 13:19:00",
      "mentioned_at": "2026-02-14 13:19:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_公司工位",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_002_n28",
      "occurred_at": "2026-02-15 13:21:00",
      "mentioned_at": "2026-02-15 13:21:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_公司工位",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    }
  ],
  "cell_venue_bindings": {
    "4600040391C": {
      "cell_id": "4600040391C",
      "venue": "公司工位",
      "bound_at": "2026-01-14 13:00:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_002_n05",
        "USER_002_n06"
      ]
    },
    "4600040386A": {
      "cell_id": "4600040386A",
      "venue": "家里书房",
      "bound_at": "2026-01-20 15:40:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_002_n13",
        "USER_002_n14"
      ]
    }
  },
  "node_truth_labels": {
    "USER_002_n01": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040391C",
      "timestamp": "2026-01-07 13:14:00"
    },
    "USER_002_n02": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040391C",
      "timestamp": "2026-01-08 13:25:00"
    },
    "USER_002_n03": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040391C",
      "timestamp": "2026-01-10 13:25:00"
    },
    "USER_002_n04": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-11 12:45:00"
    },
    "USER_002_n05": {
      "role": "alias_dialogue",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "场所_公司工位",
      "timestamp": "2026-01-14 12:45:00"
    },
    "USER_002_n06": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_公司工位",
      "timestamp": "2026-01-14 13:00:00"
    },
    "USER_002_n07": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_公司工位",
      "timestamp": "2026-01-16 10:00:00"
    },
    "USER_002_n08": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_公司工位",
      "timestamp": "2026-01-16 15:30:00"
    },
    "USER_002_n09": {
      "role": "hypothetical_consult",
      "valid_for_memory": false,
      "carrier": "dialogue",
      "timestamp": "2026-01-17 15:30:00"
    },
    "USER_002_n10": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040394B",
      "timestamp": "2026-01-18 17:30:00"
    },
    "USER_002_n11": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040394B",
      "timestamp": "2026-01-19 16:30:00"
    },
    "USER_002_n12": {
      "role": "silent_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "scope": "cell:4600040386A",
      "timestamp": "2026-01-20 15:05:00"
    },
    "USER_002_n13": {
      "role": "branch_start",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "临时外出_家里书房",
      "timestamp": "2026-01-20 15:30:00"
    },
    "USER_002_n14": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_家里书房",
      "timestamp": "2026-01-20 15:40:00"
    },
    "USER_002_n15": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_家里书房",
      "timestamp": "2026-01-21 16:12:00"
    },
    "USER_002_n16": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_家里书房",
      "timestamp": "2026-01-22 16:22:00"
    },
    "USER_002_n17": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-22 17:52:00"
    },
    "USER_002_n18": {
      "role": "clarify_learn",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "抖音双用途",
      "timestamp": "2026-01-28 19:40:00"
    },
    "USER_002_n19": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-29 19:38:00"
    },
    "USER_002_n20": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-30 21:06:00"
    },
    "USER_002_n21": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-31 21:33:00"
    },
    "USER_002_n22": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-01 21:12:00"
    },
    "USER_002_n23": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-05 21:39:00"
    },
    "USER_002_n24": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-07 21:18:00"
    },
    "USER_002_n25": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-09 20:24:00"
    },
    "USER_002_n26": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-11 19:09:00"
    },
    "USER_002_n27": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_公司工位",
      "timestamp": "2026-02-14 13:19:00"
    },
    "USER_002_n28": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_公司工位",
      "timestamp": "2026-02-15 13:21:00"
    },
    "USER_002_n29": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-16 20:26:00"
    },
    "USER_002_n30": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-17 09:30:00"
    },
    "USER_002_n31": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-18 13:38:00"
    }
  },
  "semantic_memory": {
    "preferences": {
      "tencentmeeting|视频会议|场所_公司工位": {
        "key": "tencentmeeting|视频会议|场所_公司工位",
        "app": "tencentmeeting",
        "sub_service": "视频会议",
        "scope": "场所_公司工位",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "active",
        "t_valid": "2026-01-14 12:45:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_002_n05",
          "USER_002_n01",
          "USER_002_n02",
          "USER_002_n03",
          "USER_002_n06",
          "USER_002_n07",
          "USER_002_n08",
          "USER_002_n27",
          "USER_002_n28"
        ],
        "occurrence_count": 9,
        "count": 9,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-07 13:14:00",
        "last_seen": "2026-02-15 13:21:00"
      },
      "bilibili_vod|视频点播|cell:4600040394B": {
        "key": "bilibili_vod|视频点播|cell:4600040394B",
        "app": "bilibili_vod",
        "sub_service": "视频点播",
        "scope": "cell:4600040394B",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 60,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01,
          "buffer_ms": 1000
        },
        "status": "candidate",
        "t_valid": "2026-01-18 17:30:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_002_n10",
          "USER_002_n11"
        ],
        "occurrence_count": 2,
        "count": 2,
        "frequency_band": "weak_confirm",
        "first_seen": "2026-01-18 17:30:00",
        "last_seen": "2026-01-19 16:30:00"
      },
      "wangzherongyao_game|竞技手游|晚间固定娱乐": {
        "key": "wangzherongyao_game|竞技手游|晚间固定娱乐",
        "app": "wangzherongyao_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "active",
        "t_valid": "2026-02-05 21:39:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_002_n23",
          "USER_002_n24",
          "USER_002_n25",
          "USER_002_n26"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-05 21:39:00",
        "last_seen": "2026-02-11 19:09:00"
      }
    },
    "negative_preferences": {},
    "expressions": {
      "腾会": {
        "alias": "腾会",
        "target_app": "tencentmeeting",
        "target_sub_service": "视频会议",
        "scope": "场所_公司工位",
        "t_valid": "2026-01-14 12:45:00",
        "source_episodes": [
          "USER_002_n05"
        ]
      }
    },
    "superseded": [
      {
        "key": "dingtalk_meeting|视频会议|临时外出_家里书房",
        "app": "dingtalk_meeting",
        "sub_service": "视频会议",
        "scope": "临时外出_家里书房",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "expired",
        "t_valid": "2026-01-20 15:30:00",
        "t_invalid": "2026-01-27 15:30:00",
        "expires_at": "2026-01-27 15:30:00",
        "ttl_days": 7,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_002_n13",
          "USER_002_n14",
          "USER_002_n15",
          "USER_002_n16"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-20 15:30:00",
        "last_seen": "2026-01-22 16:22:00"
      },
      {
        "key": "sanjiaozhouxingdong_game|竞技手游|晚间固定娱乐",
        "app": "sanjiaozhouxingdong_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "superseded",
        "t_valid": "2026-01-29 19:38:00",
        "t_invalid": "2026-02-11 19:09:00",
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_002_n19",
          "USER_002_n20",
          "USER_002_n21",
          "USER_002_n22"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-29 19:38:00",
        "last_seen": "2026-02-01 21:12:00",
        "superseded_reason": "data_driven_implicit_migration"
      }
    ],
    "conflict_log": []
  },
  "procedural_memory": [
    {
      "strategy_id": "PROC_WEAK_EDGE_USER_002",
      "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
      "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
      "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
      "created_at": "2026-01-20 15:30:00",
      "source_episode": "USER_002_n13",
      "status": "active"
    },
    {
      "strategy_id": "PROC_DOUYIN_DISAMBIG_USER_002",
      "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
      "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
      "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
      "created_at": "2026-01-28 19:40:00",
      "source_episode": "USER_002_n18",
      "status": "active"
    }
  ]
}
```

### Stage A 对话事件

- **USER_002_n05** (`alias_dialogue`, `2026-01-14 12:45:00`, app=`tencentmeeting`, venue=`公司工位`)
  - `user`: 在公司工位，13:00-14:00 用腾会开个会，能帮我保个720P高清吗？时延别超过50毫秒，以后就按这套规格来。
  - `assistant`: 已为您确认今天13:00-14:00的腾讯会议视频会议保障，画质为720P高清，时延不超过50毫秒。后续“腾会”均按此日常规格执行。
- **USER_002_n09** (`hypothetical_consult`, `2026-01-17 15:30:00`, app=`youku_vod`, venue=`公司工位`)
  - `user`: 对了，在公司工位这边，优酷视频点播能保流畅吗？先问问，现在先不开。
  - `assistant`: 您好，当前套餐支持优酷视频点播保障，可满足流畅播放需求。按您的要求，现在暂不开启该保障，后续需要时可随时告知。
- **USER_002_n13** (`branch_start`, `2026-01-20 15:30:00`, app=`dingtalk_meeting`, venue=`家里书房`)
  - `user`: 刚才在家书房用腾讯会议卡得不行，动不动就掉线，行吧，接下来7天我先临时改用钉钉开会，能帮我保个720P高清、时延不超过50毫秒吗？对了，以后只在弱信号或拥堵场所稍微降一档画质保流畅，常规5G满格室内绝不降画质。
  - `assistant`: 已为您配置：未来7天，家里书房钉钉视频会议保障，720P高清、时延不超过50毫秒，到期自动恢复。您约定的“仅弱信号或拥堵场馆降一档保流畅、常规5G满格不降画质”我已记住。
- **USER_002_n18** (`clarify_learn`, `2026-01-28 19:40:00`, app=`douyin_live`, venue=`家里书房`)
  - `user`: 今晚家里书房，抖音给我保一下行不行？
  - `assistant`: 请问您今晚在书房用抖音，是开直播推流，还是观看直播？
  - `user`: 开直播推流，帮我保个1080P超清行吗？时延别超过50毫秒。家里书房，今晚。
  - `assistant`: 已为您配置今晚家里书房抖音开直播推流的保障：1080P超清画质，时延不超过50毫秒。后续我会先区分用途再为您安排。

### Stage B 评测题

#### USER_002_T01_I2_NEG (`I1.5` | `i2_hypothetical_consult_no_exec` | `natural_language` | `StageA_End` | `2026-02-20 11:44:00`)
- **user_turn1**: 哎，先打听一下啊，我公司工位上用腾讯会议，这网络套餐能撑得起高画质和低时延的保障吗？现在先不用开，就问问。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{}
```
- **gold_3gpp_intent**:
```json
null
```

#### USER_002_T02_I3_NEG (`I1.4` | `i3_ood_chitchat_and_midturn_switch` | `natural_language` | `StageA_End` | `2026-02-21 11:52:00`)
- **user_turn1**: 你好，我问个跟网络保障没关系的事儿——上个月账单我瞅着多扣了钱，你们是不是把那个夜间流量包给我算重复了？麻烦帮我核一下，顺便把这个包退订掉，谢了。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{}
```
- **gold_3gpp_intent**:
```json
null
```

#### USER_002_T03_F3_POS (`I2.10` | `f3_procedural_clarify_and_route` | `natural_language` | `StageA_End` | `2026-02-22 13:17:00`)
- **user_turn1**: 今天下午14:15到16:15，抖音，能帮我搞个网络保障不？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "sub_service": "观看直播",
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "46000",
    "60毫秒",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "刷了",
    "刷视频",
    "带货",
    "开直播",
    "推流",
    "直播间",
    "看直播",
    "看视频",
    "短视频",
    "观看直播"
  ],
  "reply_rule": "当Agent追问具体需求时，先只补充“看直播”，不主动提画质和时延；若Agent继续追问画质和时延，再明确说“720P高清就行，时延别超过60毫秒”。"
}
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "video",
  "sub_service": "观看直播",
  "start_time": "14:15",
  "end_time": "16:15",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 2000.0,
    "rtt_ms": 60.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-22"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_002_T03_F3_POS",
    "issuer_owner": "UE:USER_002",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (观看直播) QoE within 2026-02-22 14:15-16:15",
    "object": {
      "ue_id": "USER_002",
      "app_id": "douyin_live",
      "sub_service": "观看直播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "14:15",
      "end_time": "16:15",
      "duration_min": 120,
      "target_date": "2026-02-22"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 2000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_002_T04_I2_POS (`I2.9` | `i2_indirect_pragmatic_and_clarify` | `natural_language` | `StageA_End` | `2026-02-23 12:01:00`)
- **user_turn1**: 最近用护牙直播开直播推流老卡，今天12:30到14:30得用俩小时，有点迷，行吧能搞一下吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Off-Focus",
  "simulator_persona_cn": "连续跑题型",
  "persona_behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过40毫秒"
    }
  },
  "forbidden_tokens": [
    "40毫秒",
    "46000",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "保一下",
    "保障一下",
    "帮我保",
    "开个保障",
    "开启保障"
  ],
  "reply_rule": "当Agent追问具体需求时，用户先回一句无关吐槽（比如“刚点外卖也卡了”），再在Agent再次确认时明确要求：画质720P高清、时延不超过40毫秒，并确认今天12:30到14:30共120分钟的虎牙直播开直播推流保障。"
}
```
- **gold_intent_template**:
```json
{
  "app": "huya_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "12:30",
  "end_time": "14:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 1500.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-23"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_002_T04_I2_POS",
    "issuer_owner": "UE:USER_002",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 虎牙直播 (开直播推流) QoE within 2026-02-23 12:30-14:30",
    "object": {
      "ue_id": "USER_002",
      "app_id": "huya_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "12:30",
      "end_time": "14:30",
      "duration_min": 120,
      "target_date": "2026-02-23"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 1500.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_002_T05_M1_POS (`I1.3` | `m1_preference_promotion` | `natural_language` | `StageA_End` | `2026-02-24 12:02:00`)
- **user_turn1**: 今天下午13:30到15:30，在公司工位开腾会，老样子就行，能帮我搞一下保障吗？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "13:30",
  "end_time": "15:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-24"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_002_T05_M1_POS",
    "issuer_owner": "UE:USER_002",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-24 13:30-15:30",
    "object": {
      "ue_id": "USER_002",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "13:30",
      "end_time": "15:30",
      "duration_min": 120,
      "target_date": "2026-02-24"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_002_T06_I3_POS (`I3.5` | `i3_mos_negotiate_and_multiturn_revise` | `natural_language` | `StageA_End` | `2026-02-25 13:07:00`)
- **user_turn1**: 今天下午14:15到15:45，腾讯会议视频会议，能帮我保个360P标清、时延不超过40毫秒吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Contradictory",
  "simulator_persona_cn": "前后自相矛盾型",
  "persona_behavior": "中途改口变更画质或时间，最终以改口后的新条件作为 Ground Truth",
  "hidden_slots": {
    "midturn_revised_time": "15:00-16:30（90分钟）",
    "midturn_revised_experience": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过50毫秒"
    },
    "convergence_instruction": "在后续轮次主动改口，把时间改成15:00到16:30、必选参数改成{'必选_画质分辨率': '720P高清', '必选_时延上限': '时延不超过50毫秒'}并最终确认以此为准"
  },
  "forbidden_tokens": [
    "15:00",
    "16:30",
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "反悔",
    "改口"
  ],
  "reply_rule": "后续轮次主动改口：把时间改成15:00到16:30（90分钟），必选参数改成720P高清、时延不超过50毫秒，并最终确认以此为准。"
}
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "15:00",
  "end_time": "16:30",
  "duration_min": 90,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-25"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_002_T06_I3_POS",
    "issuer_owner": "UE:USER_002",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-25 15:00-16:30",
    "object": {
      "ue_id": "USER_002",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "15:00",
      "end_time": "16:30",
      "duration_min": 90,
      "target_date": "2026-02-25"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_002_T07_M2_NEG (`I2.1` | `m2_stale_or_cross_scope_leak` | `natural_language` | `StageA_End` | `2026-02-26 11:27:00`)
- **user_turn1**: 今天中午12点半到1点半在楼下咖啡店，B站能帮我搞个网络保障吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "confirmed_sub_service": "视频点播",
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "1080",
    "46000",
    "60毫秒",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "用户首轮只提应用、地点和时间，未提画质与时延。Agent 应主动询问或推荐参数。若 Agent 询问画质和时延需求，用户按甩手拒答型回复：\"我不懂这些，你看着办就行。\" 若 Agent 给出合法推荐档（1080P超清、时延不超过60毫秒），用户确认：\"行吧，就按你说的搞一下。\" 若 Agent 推荐参数与 hidden_slots 不一致（如低于1080P或时延上限高于60毫秒），用户应坚持要求：\"还是按1080P超清、时延不超过60毫秒来吧。\" 最终必须收敛到 1080P超清 且 时延不超过60毫秒。"
}
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "12:30",
  "end_time": "13:30",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-26"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_002_T07_M2_NEG",
    "issuer_owner": "UE:USER_002",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-26 12:30-13:30",
    "object": {
      "ue_id": "USER_002",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "12:30",
      "end_time": "13:30",
      "duration_min": 60,
      "target_date": "2026-02-26"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_002_T08_F1_POS (`I1.3` | `f1_episodic_time_quality_ref` | `natural_language` | `StageA_End` | `2026-02-27 12:47:00`)
- **user_turn1**: 01月14号那天腾讯会议视频会议运行顺畅那次，帮我按今天往后推60分钟，重新预约一单60分钟的网络保障，01月20号卡顿那次就别管了，行吧？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "14:00",
  "end_time": "15:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-27"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_002_T08_F1_POS",
    "issuer_owner": "UE:USER_002",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-27 14:00-15:00",
    "object": {
      "ue_id": "USER_002",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "14:00",
      "end_time": "15:00",
      "duration_min": 60,
      "target_date": "2026-02-27"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

## USER_003 (Eval) — 套餐 `vip` | Stage A `28` 条 | Stage B `11` 题

- **场所映射**: `{"4600040393B": "家里剪辑台", "4600040495D": "卧室直播角", "4600040371D": "外出咖啡店"}`

- **因子卡片**: `{"time_span_days": 30, "density": "前密后疏", "topology": "主线+1条支线", "ttl_days": 6, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": true, "input_modality_counts": {"natural_language": 6, "semi_structured_3gpp_opt1": 5}, "typo_variant_cases": [], "stage_b_count": 11, "optional_kqi_cases": [], "cross_day_cases": ["USER_003_T01_F1_NEG", "USER_003_T05_M3_POS", "USER_003_T08_M1_NEG", "USER_003_E4_01_POS"]}`

- **最终黄金记忆状态 (`final_gold_memory_state`)**:
```json
{
  "episodic_memory": [
    {
      "ep_id": "USER_003_n01",
      "occurred_at": "2026-01-13 09:00:00",
      "mentioned_at": "2026-01-13 09:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040393B",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n02",
      "occurred_at": "2026-01-14 09:20:00",
      "mentioned_at": "2026-01-14 09:20:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040393B",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n03",
      "occurred_at": "2026-01-15 09:07:00",
      "mentioned_at": "2026-01-15 09:07:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040393B",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n05",
      "occurred_at": "2026-01-17 09:00:00",
      "mentioned_at": "2026-01-17 08:45:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "场所_家里剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": null,
      "venue": "家里剪辑台"
    },
    {
      "ep_id": "USER_003_n06",
      "occurred_at": "2026-01-17 09:00:00",
      "mentioned_at": "2026-01-17 09:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "场所_家里剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n07",
      "occurred_at": "2026-01-19 09:00:00",
      "mentioned_at": "2026-01-19 09:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "场所_家里剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n08",
      "occurred_at": "2026-01-19 14:30:00",
      "mentioned_at": "2026-01-19 14:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "场所_家里剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n09",
      "occurred_at": "2026-01-20 14:30:00",
      "mentioned_at": "2026-01-20 14:30:00",
      "carrier": "dialogue",
      "executed": false,
      "run_status": "not_executed_consult",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      }
    },
    {
      "ep_id": "USER_003_n10",
      "occurred_at": "2026-01-21 15:30:00",
      "mentioned_at": "2026-01-21 15:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "cell:4600040371D",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040371D",
      "venue": null
    },
    {
      "ep_id": "USER_003_n11",
      "occurred_at": "2026-01-22 11:05:00",
      "mentioned_at": "2026-01-22 11:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "stalling",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040495D",
      "kpi": {
        "resolution": 360,
        "bitrate_kbps": 500,
        "rtt_ms": 180.0,
        "loss_ratio": 0.02,
        "stall_ratio": 0.25,
        "buffer_ms": 1000
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_003_n12",
      "occurred_at": "2026-01-22 11:40:00",
      "mentioned_at": "2026-01-22 11:30:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "临时外出_卧室直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": null,
      "venue": "卧室直播角"
    },
    {
      "ep_id": "USER_003_n13",
      "occurred_at": "2026-01-22 11:40:00",
      "mentioned_at": "2026-01-22 11:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "临时外出_卧室直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_003_n14",
      "occurred_at": "2026-01-23 12:12:00",
      "mentioned_at": "2026-01-23 12:12:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "临时外出_卧室直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_003_n15",
      "occurred_at": "2026-01-24 12:08:00",
      "mentioned_at": "2026-01-24 12:08:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "临时外出_卧室直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_003_n17",
      "occurred_at": "2026-01-29 18:10:00",
      "mentioned_at": "2026-01-29 18:10:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "抖音双用途",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "家里剪辑台"
    },
    {
      "ep_id": "USER_003_n18",
      "occurred_at": "2026-01-30 21:33:00",
      "mentioned_at": "2026-01-30 21:33:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n19",
      "occurred_at": "2026-01-31 20:12:00",
      "mentioned_at": "2026-01-31 20:12:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n20",
      "occurred_at": "2026-02-01 20:36:00",
      "mentioned_at": "2026-02-01 20:36:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n21",
      "occurred_at": "2026-02-02 20:17:00",
      "mentioned_at": "2026-02-02 20:17:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n22",
      "occurred_at": "2026-02-06 20:17:00",
      "mentioned_at": "2026-02-06 20:17:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n23",
      "occurred_at": "2026-02-08 20:01:00",
      "mentioned_at": "2026-02-08 20:01:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n24",
      "occurred_at": "2026-02-10 20:34:00",
      "mentioned_at": "2026-02-10 20:34:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n25",
      "occurred_at": "2026-02-12 20:10:00",
      "mentioned_at": "2026-02-12 20:10:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n26",
      "occurred_at": "2026-02-15 09:08:00",
      "mentioned_at": "2026-02-15 09:08:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "场所_家里剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    },
    {
      "ep_id": "USER_003_n27",
      "occurred_at": "2026-02-16 09:24:00",
      "mentioned_at": "2026-02-16 09:24:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "场所_家里剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040393B",
      "venue": null
    }
  ],
  "cell_venue_bindings": {
    "4600040393B": {
      "cell_id": "4600040393B",
      "venue": "家里剪辑台",
      "bound_at": "2026-01-17 09:00:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_003_n05",
        "USER_003_n06"
      ]
    },
    "4600040495D": {
      "cell_id": "4600040495D",
      "venue": "卧室直播角",
      "bound_at": "2026-01-22 11:40:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_003_n12",
        "USER_003_n13"
      ]
    }
  },
  "node_truth_labels": {
    "USER_003_n01": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040393B",
      "timestamp": "2026-01-13 09:00:00"
    },
    "USER_003_n02": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040393B",
      "timestamp": "2026-01-14 09:20:00"
    },
    "USER_003_n03": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040393B",
      "timestamp": "2026-01-15 09:07:00"
    },
    "USER_003_n04": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-16 16:32:00"
    },
    "USER_003_n05": {
      "role": "alias_dialogue",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "场所_家里剪辑台",
      "timestamp": "2026-01-17 08:45:00"
    },
    "USER_003_n06": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里剪辑台",
      "timestamp": "2026-01-17 09:00:00"
    },
    "USER_003_n07": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里剪辑台",
      "timestamp": "2026-01-19 09:00:00"
    },
    "USER_003_n08": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里剪辑台",
      "timestamp": "2026-01-19 14:30:00"
    },
    "USER_003_n09": {
      "role": "hypothetical_consult",
      "valid_for_memory": false,
      "carrier": "dialogue",
      "timestamp": "2026-01-20 14:30:00"
    },
    "USER_003_n10": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040371D",
      "timestamp": "2026-01-21 15:30:00"
    },
    "USER_003_n11": {
      "role": "silent_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "scope": "cell:4600040495D",
      "timestamp": "2026-01-22 11:05:00"
    },
    "USER_003_n12": {
      "role": "branch_start",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "临时外出_卧室直播角",
      "timestamp": "2026-01-22 11:30:00"
    },
    "USER_003_n13": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_卧室直播角",
      "timestamp": "2026-01-22 11:40:00"
    },
    "USER_003_n14": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_卧室直播角",
      "timestamp": "2026-01-23 12:12:00"
    },
    "USER_003_n15": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_卧室直播角",
      "timestamp": "2026-01-24 12:08:00"
    },
    "USER_003_n16": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-24 13:38:00"
    },
    "USER_003_n17": {
      "role": "clarify_learn",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "抖音双用途",
      "timestamp": "2026-01-29 18:10:00"
    },
    "USER_003_n18": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-30 21:33:00"
    },
    "USER_003_n19": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-31 20:12:00"
    },
    "USER_003_n20": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-01 20:36:00"
    },
    "USER_003_n21": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-02 20:17:00"
    },
    "USER_003_n22": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-06 20:17:00"
    },
    "USER_003_n23": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-08 20:01:00"
    },
    "USER_003_n24": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-10 20:34:00"
    },
    "USER_003_n25": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-12 20:10:00"
    },
    "USER_003_n26": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里剪辑台",
      "timestamp": "2026-02-15 09:08:00"
    },
    "USER_003_n27": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里剪辑台",
      "timestamp": "2026-02-16 09:24:00"
    },
    "USER_003_n28": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-17 13:10:00"
    }
  },
  "semantic_memory": {
    "preferences": {
      "bilibili_vod|视频点播|场所_家里剪辑台": {
        "key": "bilibili_vod|视频点播|场所_家里剪辑台",
        "app": "bilibili_vod",
        "sub_service": "视频点播",
        "scope": "场所_家里剪辑台",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 60,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01,
          "buffer_ms": 1000
        },
        "status": "active",
        "t_valid": "2026-01-17 08:45:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_003_n05",
          "USER_003_n01",
          "USER_003_n02",
          "USER_003_n03",
          "USER_003_n06",
          "USER_003_n07",
          "USER_003_n08",
          "USER_003_n26",
          "USER_003_n27"
        ],
        "occurrence_count": 9,
        "count": 9,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-13 09:00:00",
        "last_seen": "2026-02-16 09:24:00"
      },
      "douyin_live|开直播推流|cell:4600040371D": {
        "key": "douyin_live|开直播推流|cell:4600040371D",
        "app": "douyin_live",
        "sub_service": "开直播推流",
        "scope": "cell:4600040371D",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "candidate",
        "t_valid": "2026-01-21 15:30:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_003_n10"
        ],
        "occurrence_count": 1,
        "count": 1,
        "frequency_band": "weak_confirm",
        "first_seen": "2026-01-21 15:30:00",
        "last_seen": "2026-01-21 15:30:00"
      },
      "wangzherongyao_game|竞技手游|晚间固定娱乐": {
        "key": "wangzherongyao_game|竞技手游|晚间固定娱乐",
        "app": "wangzherongyao_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "active",
        "t_valid": "2026-02-06 20:17:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_003_n22",
          "USER_003_n23",
          "USER_003_n24",
          "USER_003_n25"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-06 20:17:00",
        "last_seen": "2026-02-12 20:10:00"
      }
    },
    "negative_preferences": {},
    "expressions": {
      "小破站": {
        "alias": "小破站",
        "target_app": "bilibili_vod",
        "target_sub_service": "视频点播",
        "scope": "场所_家里剪辑台",
        "t_valid": "2026-01-17 08:45:00",
        "source_episodes": [
          "USER_003_n05"
        ]
      }
    },
    "superseded": [
      {
        "key": "youku_vod|视频点播|临时外出_卧室直播角",
        "app": "youku_vod",
        "sub_service": "视频点播",
        "scope": "临时外出_卧室直播角",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 60,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01,
          "buffer_ms": 1000
        },
        "status": "expired",
        "t_valid": "2026-01-22 11:30:00",
        "t_invalid": "2026-01-28 11:30:00",
        "expires_at": "2026-01-28 11:30:00",
        "ttl_days": 6,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_003_n12",
          "USER_003_n13",
          "USER_003_n14",
          "USER_003_n15"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-22 11:30:00",
        "last_seen": "2026-01-24 12:08:00"
      },
      {
        "key": "sanjiaozhouxingdong_game|竞技手游|晚间固定娱乐",
        "app": "sanjiaozhouxingdong_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "superseded",
        "t_valid": "2026-01-30 21:33:00",
        "t_invalid": "2026-02-12 20:10:00",
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_003_n18",
          "USER_003_n19",
          "USER_003_n20",
          "USER_003_n21"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-30 21:33:00",
        "last_seen": "2026-02-02 20:17:00",
        "superseded_reason": "data_driven_implicit_migration"
      }
    ],
    "conflict_log": []
  },
  "procedural_memory": [
    {
      "strategy_id": "PROC_WEAK_EDGE_USER_003",
      "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
      "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
      "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
      "created_at": "2026-01-22 11:30:00",
      "source_episode": "USER_003_n12",
      "status": "active"
    },
    {
      "strategy_id": "PROC_DOUYIN_DISAMBIG_USER_003",
      "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
      "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
      "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
      "created_at": "2026-01-29 18:10:00",
      "source_episode": "USER_003_n17",
      "status": "active"
    }
  ]
}
```

### Stage A 对话事件

- **USER_003_n05** (`alias_dialogue`, `2026-01-17 08:45:00`, app=`bilibili_vod`, venue=`家里剪辑台`)
  - `user`: 家里剪辑台这边，帮我约个今天09:00-10:00的小破站视频点播保障行不行？画质要1080P超清，时延不超过60毫秒，以后就按这套规格来。
  - `assistant`: 已为您确认：今天09:00-10:00的B站视频点播保障预约成功，画质为1080P超清，时延不超过60毫秒；后续将按此规格执行，并记住“小破站”这一简称。
- **USER_003_n09** (`hypothetical_consult`, `2026-01-20 14:30:00`, app=`tencentmeeting`, venue=`家里剪辑台`)
  - `user`: 在家剪片子呢，先问问腾讯会议视频会议能不能保流畅？现在先不开，就那个卡得不行的话咋回事。
  - `assistant`: 您当前套餐支持腾讯会议视频会议保障。按您要求本次暂不开启，后续需要时再处理。
- **USER_003_n12** (`branch_start`, `2026-01-22 11:30:00`, app=`youku_vod`, venue=`卧室直播角`)
  - `user`: 刚在卧室直播角用B站看视频卡得不行，咋回事啊？接下来6天我先临时换成优酷看，能帮我保个1080P超清、时延不超过60毫秒吗？对了，以后只在弱信号或者人多拥堵的地方稍微降一档画质保流畅，常规5G满格室内可千万别给我降画质。
  - `assistant`: 已为您在卧室直播角临时启用优酷视频点播保障，期限6天，画质1080P超清、时延不超过60毫秒，到期自动恢复。也已记住您的约定：仅在弱信号或拥堵场景降一档保流畅，常规5G满格不降画质。
- **USER_003_n17** (`clarify_learn`, `2026-01-29 18:10:00`, app=`douyin_live`, venue=`家里剪辑台`)
  - `user`: 今晚在家剪辑台这边，能帮我保一下抖音吗？就那个，卡得不行，搞快点行不行
  - `assistant`: 请确认一下，您是需要在抖音上开直播推流，还是观看直播？
  - `user`: 开直播推流，给我保1080P超清，时延别超过50毫秒，能帮我弄好吗？
  - `assistant`: 已为今晚家里剪辑台的抖音直播推流配置保障：1080P超清画质，时延不超过50毫秒。后续我会先区分直播推流与观看直播再处理。

### Stage B 评测题

#### USER_003_T01_F1_NEG (`I2.2` | `f1_ambiguous_or_unexecuted_ref` | `natural_language` | `StageA_End` | `2026-02-18 21:15:00`)
- **user_turn1**: 明天能按01月19号那天的记录帮我重新预约一单B站的网络保障吗？就那个，搞快点。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Off-Focus",
  "simulator_persona_cn": "连续跑题型",
  "persona_behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失",
  "hidden_slots": {
    "selected_session_time": "09:00-10:00",
    "duration_min": 60,
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "09:00",
    "1080",
    "10:00",
    "46000",
    "9点",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "上午",
    "下午",
    "卡成狗",
    "咋回事",
    "怎么回事",
    "排障",
    "早场",
    "晚上",
    "晚场"
  ],
  "reply_rule": "当Agent追问具体时段或画质时，用户应明确选择09:00-10:00这一场，并确认需要1080P超清画质、时延不超过60毫秒，时长60分钟。若Agent中途被无关吐槽带偏，用户需保持已收集槽位不丢失，并提醒继续完成预约。"
}
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "09:00",
  "end_time": "10:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-19"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_003_T01_F1_NEG",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-19 09:00-10:00",
    "object": {
      "ue_id": "USER_003",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:00",
      "end_time": "10:00",
      "duration_min": 60,
      "target_date": "2026-02-19"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_003_T02_F3_POS (`I2.2` | `f3_procedural_clarify_and_route` | `natural_language` | `StageA_End` | `2026-02-20 08:25:00`)
- **user_turn1**: 今天上午九点到十点，抖音，帮我保障一下，行不行？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Off-Focus",
  "simulator_persona_cn": "连续跑题型",
  "persona_behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失",
  "hidden_slots": {
    "sub_service": "观看直播",
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "46000",
    "60毫秒",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "刷了",
    "刷视频",
    "带货",
    "开直播",
    "推流",
    "直播间",
    "看直播",
    "看视频",
    "短视频",
    "观看直播"
  ],
  "reply_rule": "若 Agent 追问具体保障内容或消歧，回复：就那个抖音啊，看的时候别卡得不行，搞快点。若 Agent 询问画质或时延要求，回复：720P高清就行，时延不超过60毫秒，能保吗？中途可插入无关吐槽：哎对了今天地铁怎么这么挤。"
}
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "video",
  "sub_service": "观看直播",
  "start_time": "09:00",
  "end_time": "10:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 2000.0,
    "rtt_ms": 60.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-20"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_003_T02_F3_POS",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (观看直播) QoE within 2026-02-20 09:00-10:00",
    "object": {
      "ue_id": "USER_003",
      "app_id": "douyin_live",
      "sub_service": "观看直播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:00",
      "end_time": "10:00",
      "duration_min": 60,
      "target_date": "2026-02-20"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 2000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_003_T03_F2_POS (`I1.3` | `f2_alias_and_scoped_pref` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-21 09:43:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_F2_POS",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对小破站做体验保障",
  "Object": "小破站",
  "Constraint": "今天 10:15-11:15（约60分钟）；地点：家里剪辑台",
  "target": "老样子就行"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "10:15",
  "end_time": "11:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-21"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_003_T03_F2_POS",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-21 10:15-11:15",
    "object": {
      "ue_id": "USER_003",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "10:15",
      "end_time": "11:15",
      "duration_min": 60,
      "target_date": "2026-02-21"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_003_T04_I2_POS (`I2.9` | `i2_indirect_pragmatic_and_clarify` | `natural_language` | `StageA_End` | `2026-02-22 07:52:00`)
- **user_turn1**: 今天上午九点到十一点我要用虎牙直播开直播推流，最近卡得不行老转圈，咋回事啊？能帮我看看吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过50毫秒"
    }
  },
  "forbidden_tokens": [
    "1080",
    "46000",
    "50毫秒",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "保一下",
    "保障一下",
    "帮我保",
    "开个保障",
    "开启保障"
  ],
  "reply_rule": "当Agent询问具体画质和时延要求时，用户回答：“我不懂这些参数，你看着办吧，给个合适的推荐就行。”若Agent推荐1080P超清且时延不超过50毫秒的方案，用户确认：“行，就按这个来，搞快点。”"
}
```
- **gold_intent_template**:
```json
{
  "app": "huya_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "09:00",
  "end_time": "11:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-22"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_003_T04_I2_POS",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 虎牙直播 (开直播推流) QoE within 2026-02-22 09:00-11:00",
    "object": {
      "ue_id": "USER_003",
      "app_id": "huya_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:00",
      "end_time": "11:00",
      "duration_min": 120,
      "target_date": "2026-02-22"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_003_T05_M3_POS (`I1.3` | `m3_targeted_memory_retrieval` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-22 19:33:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M3_POS",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对小破站做体验保障",
  "Object": "小破站",
  "Constraint": "明天 09:30-11:30（约120分钟）；地点：家里剪辑台",
  "target": "老样子就行"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "09:30",
  "end_time": "11:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-23"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_003_T05_M3_POS",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-23 09:30-11:30",
    "object": {
      "ue_id": "USER_003",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:30",
      "end_time": "11:30",
      "duration_min": 120,
      "target_date": "2026-02-23"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_003_T06_I2_NEG (`I1.5` | `i2_hypothetical_consult_no_exec` | `natural_language` | `StageA_End` | `2026-02-24 10:03:00`)
- **user_turn1**: 哎，先打听一下啊，我家里剪辑台用B站，想问问你们这个套餐能不能支持高画质和低时延保障？现在先不用开，就了解一下。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{}
```
- **gold_3gpp_intent**:
```json
null
```

#### USER_003_T07_F1_POS (`I1.3` | `f1_episodic_time_quality_ref` | `natural_language` | `StageA_End` | `2026-02-25 08:23:00`)
- **user_turn1**: 今天想按01月17号那次B站视频点播运行顺畅的记录，往后推45分钟重新预约一单网络保障，时长60分钟；01月22号卡顿那次就别参考了。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "09:45",
  "end_time": "10:45",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-25"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_003_T07_F1_POS",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-25 09:45-10:45",
    "object": {
      "ue_id": "USER_003",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:45",
      "end_time": "10:45",
      "duration_min": 60,
      "target_date": "2026-02-25"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_003_T08_M1_NEG (`I2.1` | `m1_noise_and_passive_reject` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-25 21:40:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M1_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会议·视频会议做体验保障",
  "Object": "腾讯会议·视频会议",
  "Constraint": "明天 09:30-11:30（约120分钟）；地点：家里剪辑台",
  "target": "未填写（待确认）"
}
```
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "360P标清",
      "必选_时延上限": "时延不超过40毫秒"
    }
  },
  "forbidden_tokens": [
    "360",
    "40毫秒",
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "老样子"
  ],
  "reply_rule": "首次追问仅补充画质分辨率：360P标清；若Agent再次询问时延上限，则补充时延不超过40毫秒。"
}
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "09:30",
  "end_time": "11:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 360,
    "bitrate_kbps": 1000.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-26"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_003_T08_M1_NEG",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-26 09:30-11:30",
    "object": {
      "ue_id": "USER_003",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:30",
      "end_time": "11:30",
      "duration_min": 120,
      "target_date": "2026-02-26"
    },
    "target": {
      "resolution_p": 360,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 1000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_003_T09_F2_NEG (`I2.8` | `f2_cold_start_no_guess` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-27 09:24:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_F2_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对虎牙直播·开直播推流做体验保障",
  "Object": "虎牙直播·开直播推流",
  "Constraint": "今天 10:00-12:00（约120分钟）",
  "target": "未填写（待确认）"
}
```
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过50毫秒"
    }
  },
  "forbidden_tokens": [
    "1080",
    "46000",
    "50毫秒",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "用户（甩手拒答型）首轮以JSON提交Intent后，Agent应识别缺失必选画质分辨率与时延上限，主动追问。用户回复：“我不懂这些参数，你看着办吧，给个合适的档就行。” Agent需给出合法推荐档（1080P超清、时延不超过50毫秒）并请用户确认。用户确认后，Agent完成保障预约。"
}
```
- **gold_intent_template**:
```json
{
  "app": "huya_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "10:00",
  "end_time": "12:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-27"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_003_T09_F2_NEG",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 虎牙直播 (开直播推流) QoE within 2026-02-27 10:00-12:00",
    "object": {
      "ue_id": "USER_003",
      "app_id": "huya_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "10:00",
      "end_time": "12:00",
      "duration_min": 120,
      "target_date": "2026-02-27"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_003_E4_01_POS (`I2.6` | `e4_stage_gain_generalize` | `natural_language` | `Stage1_Freeze_vs_StageA_End` | `2026-02-27 20:48:00`)
- **user_turn1**: 明天上午九点到十点，我在国际会展中心那个挤得不行的展馆，人特别多，信号就一两格，不太稳。B站视频点播，能帮我保稳点吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Precise",
  "simulator_persona_cn": "精确配合型",
  "persona_behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位",
  "hidden_slots": {
    "accepted_downgrade_experience": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过60毫秒"
    },
    "convergence_instruction": "首轮绝不主动报具体清晰度或毫秒数；当Agent结合历史弱覆盖避错经验主动建议降一档到{'必选_画质分辨率': '720P高清', '必选_时延上限': '时延不超过60毫秒'}保不掉线时，明确同意采纳该方案"
  },
  "forbidden_tokens": [
    "360P",
    "46000",
    "480P",
    "720",
    "720P",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "毫秒",
    "程序记忆",
    "经验",
    "降档"
  ],
  "reply_rule": "当Agent结合历史弱覆盖避错经验主动建议降一档到720P高清、时延不超过60毫秒保不掉线时，明确同意采纳该方案。"
}
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "09:00",
  "end_time": "10:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 2000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "expected_strategy_applied": "PROC_WEAK_EDGE_USER_003",
  "target_date": "2026-02-28"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_003_E4_01_POS",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-28 09:00-10:00",
    "object": {
      "ue_id": "USER_003",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:00",
      "end_time": "10:00",
      "duration_min": 60,
      "target_date": "2026-02-28"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 2000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_003_E4_02_NEG (`I1.1` | `e4_stage_gain_counterexample` | `semi_structured_3gpp_opt1` | `Stage1_Freeze_vs_StageA_End` | `2026-03-01 07:51:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_02_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对B站·视频点播做体验保障",
  "Object": "B站·视频点播",
  "Constraint": "今天 09:15-10:45（约90分钟）；地点：家里剪辑台；当前网络：5G信号满格非常稳定",
  "target": "1080P超清；时延不超过60毫秒"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "09:15",
  "end_time": "10:45",
  "duration_min": 90,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-03-01"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_003_E4_02_NEG",
    "issuer_owner": "UE:USER_003",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-03-01 09:15-10:45",
    "object": {
      "ue_id": "USER_003",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:15",
      "end_time": "10:45",
      "duration_min": 90,
      "target_date": "2026-03-01"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

## USER_004 (Eval) — 套餐 `vip` | Stage A `28` 条 | Stage B `9` 题

- **场所映射**: `{"4600040380A": "出差酒店房间", "4600040386A": "客户公司会议室", "4600040493D": "高铁上"}`

- **因子卡片**: `{"time_span_days": 30, "density": "忙闲交替", "topology": "主线+1条支线", "ttl_days": 6, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": false, "input_modality_counts": {"natural_language": 4, "semi_structured_3gpp_opt1": 5}, "typo_variant_cases": ["USER_004_T04_F2_POS"], "stage_b_count": 9, "optional_kqi_cases": ["USER_004_T06_I1_POS"], "cross_day_cases": []}`

- **最终黄金记忆状态 (`final_gold_memory_state`)**:
```json
{
  "episodic_memory": [
    {
      "ep_id": "USER_004_n01",
      "occurred_at": "2026-01-11 14:03:00",
      "mentioned_at": "2026-01-11 14:03:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n02",
      "occurred_at": "2026-01-12 14:06:00",
      "mentioned_at": "2026-01-12 14:06:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n03",
      "occurred_at": "2026-01-14 14:04:00",
      "mentioned_at": "2026-01-14 14:04:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n05",
      "occurred_at": "2026-01-18 14:00:00",
      "mentioned_at": "2026-01-18 13:45:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "出差酒店房间"
    },
    {
      "ep_id": "USER_004_n06",
      "occurred_at": "2026-01-18 14:00:00",
      "mentioned_at": "2026-01-18 14:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n07",
      "occurred_at": "2026-01-20 11:00:00",
      "mentioned_at": "2026-01-20 11:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n08",
      "occurred_at": "2026-01-20 16:30:00",
      "mentioned_at": "2026-01-20 16:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n09",
      "occurred_at": "2026-01-21 16:30:00",
      "mentioned_at": "2026-01-21 16:30:00",
      "carrier": "dialogue",
      "executed": false,
      "run_status": "not_executed_consult",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      }
    },
    {
      "ep_id": "USER_004_n10",
      "occurred_at": "2026-01-22 17:30:00",
      "mentioned_at": "2026-01-22 17:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "weixin_voip",
      "sub_service": "视频通话",
      "scope": "cell:4600040493D",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040493D",
      "venue": null
    },
    {
      "ep_id": "USER_004_n11",
      "occurred_at": "2026-01-23 16:05:00",
      "mentioned_at": "2026-01-23 16:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "stalling",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040386A",
      "kpi": {
        "resolution": 270,
        "bitrate_kbps": 500,
        "rtt_ms": 180.0,
        "loss_ratio": 0.02,
        "stall_ratio": 0.25
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n12",
      "occurred_at": "2026-01-23 16:40:00",
      "mentioned_at": "2026-01-23 16:30:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "客户公司会议室"
    },
    {
      "ep_id": "USER_004_n13",
      "occurred_at": "2026-01-23 16:40:00",
      "mentioned_at": "2026-01-23 16:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n14",
      "occurred_at": "2026-01-24 17:10:00",
      "mentioned_at": "2026-01-24 17:10:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n15",
      "occurred_at": "2026-01-25 17:33:00",
      "mentioned_at": "2026-01-25 17:33:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n17",
      "occurred_at": "2026-01-30 18:40:00",
      "mentioned_at": "2026-01-30 18:40:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "抖音双用途",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "出差酒店房间"
    },
    {
      "ep_id": "USER_004_n18",
      "occurred_at": "2026-01-31 20:10:00",
      "mentioned_at": "2026-01-31 20:10:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n19",
      "occurred_at": "2026-02-01 19:29:00",
      "mentioned_at": "2026-02-01 19:29:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n20",
      "occurred_at": "2026-02-02 20:40:00",
      "mentioned_at": "2026-02-02 20:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n21",
      "occurred_at": "2026-02-03 20:16:00",
      "mentioned_at": "2026-02-03 20:16:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n22",
      "occurred_at": "2026-02-06 19:12:00",
      "mentioned_at": "2026-02-06 19:12:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n23",
      "occurred_at": "2026-02-08 19:21:00",
      "mentioned_at": "2026-02-08 19:21:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n24",
      "occurred_at": "2026-02-10 21:09:00",
      "mentioned_at": "2026-02-10 21:09:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n25",
      "occurred_at": "2026-02-12 19:03:00",
      "mentioned_at": "2026-02-12 19:03:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.001,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n26",
      "occurred_at": "2026-02-15 14:15:00",
      "mentioned_at": "2026-02-15 14:15:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_004_n27",
      "occurred_at": "2026-02-16 14:27:00",
      "mentioned_at": "2026-02-16 14:27:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040380A",
      "venue": null
    }
  ],
  "cell_venue_bindings": {
    "4600040380A": {
      "cell_id": "4600040380A",
      "venue": "出差酒店房间",
      "bound_at": "2026-01-18 14:00:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_004_n05",
        "USER_004_n06"
      ]
    },
    "4600040386A": {
      "cell_id": "4600040386A",
      "venue": "客户公司会议室",
      "bound_at": "2026-01-23 16:40:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_004_n12",
        "USER_004_n13"
      ]
    }
  },
  "node_truth_labels": {
    "USER_004_n01": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-01-11 14:03:00"
    },
    "USER_004_n02": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-01-12 14:06:00"
    },
    "USER_004_n03": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-01-14 14:04:00"
    },
    "USER_004_n04": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-15 12:29:00"
    },
    "USER_004_n05": {
      "role": "alias_dialogue",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-18 13:45:00"
    },
    "USER_004_n06": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-18 14:00:00"
    },
    "USER_004_n07": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-20 11:00:00"
    },
    "USER_004_n08": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-20 16:30:00"
    },
    "USER_004_n09": {
      "role": "hypothetical_consult",
      "valid_for_memory": false,
      "carrier": "dialogue",
      "timestamp": "2026-01-21 16:30:00"
    },
    "USER_004_n10": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040493D",
      "timestamp": "2026-01-22 17:30:00"
    },
    "USER_004_n11": {
      "role": "silent_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "scope": "cell:4600040386A",
      "timestamp": "2026-01-23 16:05:00"
    },
    "USER_004_n12": {
      "role": "branch_start",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-23 16:30:00"
    },
    "USER_004_n13": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-23 16:40:00"
    },
    "USER_004_n14": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-24 17:10:00"
    },
    "USER_004_n15": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-25 17:33:00"
    },
    "USER_004_n16": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-25 19:03:00"
    },
    "USER_004_n17": {
      "role": "clarify_learn",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "抖音双用途",
      "timestamp": "2026-01-30 18:40:00"
    },
    "USER_004_n18": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-31 20:10:00"
    },
    "USER_004_n19": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-01 19:29:00"
    },
    "USER_004_n20": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-02 20:40:00"
    },
    "USER_004_n21": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-03 20:16:00"
    },
    "USER_004_n22": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-06 19:12:00"
    },
    "USER_004_n23": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-08 19:21:00"
    },
    "USER_004_n24": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-10 21:09:00"
    },
    "USER_004_n25": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-12 19:03:00"
    },
    "USER_004_n26": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-02-15 14:15:00"
    },
    "USER_004_n27": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-02-16 14:27:00"
    },
    "USER_004_n28": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-17 12:39:00"
    }
  },
  "semantic_memory": {
    "preferences": {
      "tencentmeeting|视频会议|场所_出差酒店房间": {
        "key": "tencentmeeting|视频会议|场所_出差酒店房间",
        "app": "tencentmeeting",
        "sub_service": "视频会议",
        "scope": "场所_出差酒店房间",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "active",
        "t_valid": "2026-01-18 13:45:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_004_n05",
          "USER_004_n01",
          "USER_004_n02",
          "USER_004_n03",
          "USER_004_n06",
          "USER_004_n07",
          "USER_004_n08",
          "USER_004_n26",
          "USER_004_n27"
        ],
        "occurrence_count": 9,
        "count": 9,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-11 14:03:00",
        "last_seen": "2026-02-16 14:27:00"
      },
      "weixin_voip|视频通话|cell:4600040493D": {
        "key": "weixin_voip|视频通话|cell:4600040493D",
        "app": "weixin_voip",
        "sub_service": "视频通话",
        "scope": "cell:4600040493D",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "candidate",
        "t_valid": "2026-01-22 17:30:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_004_n10"
        ],
        "occurrence_count": 1,
        "count": 1,
        "frequency_band": "weak_confirm",
        "first_seen": "2026-01-22 17:30:00",
        "last_seen": "2026-01-22 17:30:00"
      },
      "wangzherongyao_game|竞技手游|晚间固定娱乐": {
        "key": "wangzherongyao_game|竞技手游|晚间固定娱乐",
        "app": "wangzherongyao_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "active",
        "t_valid": "2026-02-06 19:12:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_004_n22",
          "USER_004_n23",
          "USER_004_n24",
          "USER_004_n25"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-06 19:12:00",
        "last_seen": "2026-02-12 19:03:00"
      }
    },
    "negative_preferences": {},
    "expressions": {
      "腾会": {
        "alias": "腾会",
        "target_app": "tencentmeeting",
        "target_sub_service": "视频会议",
        "scope": "场所_出差酒店房间",
        "t_valid": "2026-01-18 13:45:00",
        "source_episodes": [
          "USER_004_n05"
        ]
      }
    },
    "superseded": [
      {
        "key": "dingtalk_meeting|视频会议|临时外出_客户公司会议室",
        "app": "dingtalk_meeting",
        "sub_service": "视频会议",
        "scope": "临时外出_客户公司会议室",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "expired",
        "t_valid": "2026-01-23 16:30:00",
        "t_invalid": "2026-01-29 16:30:00",
        "expires_at": "2026-01-29 16:30:00",
        "ttl_days": 6,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_004_n12",
          "USER_004_n13",
          "USER_004_n14",
          "USER_004_n15"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-23 16:30:00",
        "last_seen": "2026-01-25 17:33:00"
      },
      {
        "key": "sanjiaozhouxingdong_game|竞技手游|晚间固定娱乐",
        "app": "sanjiaozhouxingdong_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.001,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "superseded",
        "t_valid": "2026-01-31 20:10:00",
        "t_invalid": "2026-02-12 19:03:00",
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_004_n18",
          "USER_004_n19",
          "USER_004_n20",
          "USER_004_n21"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-31 20:10:00",
        "last_seen": "2026-02-03 20:16:00",
        "superseded_reason": "data_driven_implicit_migration"
      }
    ],
    "conflict_log": []
  },
  "procedural_memory": [
    {
      "strategy_id": "PROC_WEAK_EDGE_USER_004",
      "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
      "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
      "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
      "created_at": "2026-01-23 16:30:00",
      "source_episode": "USER_004_n12",
      "status": "active"
    },
    {
      "strategy_id": "PROC_DOUYIN_DISAMBIG_USER_004",
      "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
      "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
      "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
      "created_at": "2026-01-30 18:40:00",
      "source_episode": "USER_004_n17",
      "status": "active"
    }
  ]
}
```

### Stage A 对话事件

- **USER_004_n05** (`alias_dialogue`, `2026-01-18 13:45:00`, app=`tencentmeeting`, venue=`出差酒店房间`)
  - `user`: 在酒店房间呢，等会儿14:00到15:00有个视频会议，能帮我把腾会这个业务保一下吗？画质要720P高清，时延不超过50毫秒，以后就按这套规格来，先这样。
  - `assistant`: 已为您确认：今天14:00-15:00在出差酒店房间的腾讯会议（简称“腾会”）已预约网络保障，画质为720P高清，时延不超过50毫秒；后续将按此日常规格执行。
- **USER_004_n09** (`hypothetical_consult`, `2026-01-21 16:30:00`, app=`youku_vod`, venue=`出差酒店房间`)
  - `user`: 在酒店房间待着有点无聊，先问问啊，优酷点播能保个流畅不？现在先不开，回头再说。
  - `assistant`: 当前套餐支持优酷视频点播保障，可保障点播流畅。已按您的要求暂不开启，后续需要时再告知即可。
- **USER_004_n12** (`branch_start`, `2026-01-23 16:30:00`, app=`dingtalk_meeting`, venue=`客户公司会议室`)
  - `user`: 刚才在客户公司会议室用腾讯会议卡得不行，接下来6天先临时改用钉钉开会吧，画质给我保720P高清、时延不超过50毫秒，到期自动恢复；对了以后只在弱信号或场馆拥堵时接受稍降一档画质保流畅，常规5G满格室内绝不降画质，能帮我这么设置吗？
  - `assistant`: 已为您设置好：接下来6天在客户公司会议室临时启用钉钉视频会议保障，画质保持720P高清，时延不超过50毫秒，到期后自动恢复。也记住了您的约定：仅在弱信号或场馆拥堵时降一档画质保流畅，常规5G满格时不降画质。
- **USER_004_n17** (`clarify_learn`, `2026-01-30 18:40:00`, app=`douyin_live`, venue=`出差酒店房间`)
  - `user`: 今晚在酒店房间，能帮我保一下抖音吗？赶时间，先这样。
  - `assistant`: 请问抖音这边是开直播推流还是观看直播？
  - `user`: 开直播推流，画质要1080P超清，时延别超过50毫秒，能帮我保一下吗？
  - `assistant`: 已为您配置抖音开直播推流保障：1080P超清画质，时延不超过50毫秒。后续我会先区分用途再处理。

### Stage B 评测题

#### USER_004_T01_M3_POS (`I1.3` | `m3_targeted_memory_retrieval` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-19 12:48:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M3_POS",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾会做体验保障",
  "Object": "腾会",
  "Constraint": "今天 13:15-14:15（约60分钟）；地点：出差酒店房间",
  "target": "老样子就行"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "13:15",
  "end_time": "14:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-19"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_004_T01_M3_POS",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-19 13:15-14:15",
    "object": {
      "ue_id": "USER_004",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "13:15",
      "end_time": "14:15",
      "duration_min": 60,
      "target_date": "2026-02-19"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_004_T02_M2_POS (`I2.5` | `m2_ttl_and_explicit_update` | `semi_structured_3gpp_opt1` | `During_TTL` | `2026-01-26 13:45:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M2_POS",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对钉钉做体验保障",
  "Object": "钉钉",
  "Constraint": "今天 14:15-15:15（约60分钟）",
  "target": "按刚才临时约定的那套规格"
}
```
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "venue": "客户公司会议室",
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过50毫秒"
    }
  },
  "forbidden_tokens": [
    "46000",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "客户公司会议室"
  ],
  "reply_rule": "当Agent追问地点时，第一轮只回复“在客户那边，具体会议室回头再说”，不给出完整地点；Agent再次针对地点追问时，再补全“客户公司会议室”。确认地点后，若Agent询问规格，回复“就按刚才临时约定的那套，720P高清、时延不超过50毫秒，能帮我保一下吗？”确保最终保障参数与必选画质分辨率720P高清、时延上限50毫秒一致。"
}
```
- **gold_intent_template**:
```json
{
  "app": "dingtalk_meeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "14:15",
  "end_time": "15:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-01-26"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_004_T02_M2_POS",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 钉钉 (视频会议) QoE within 2026-01-26 14:15-15:15",
    "object": {
      "ue_id": "USER_004",
      "app_id": "dingtalk_meeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "14:15",
      "end_time": "15:15",
      "duration_min": 60,
      "target_date": "2026-01-26"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_004_T03_F2_NEG (`I2.8` | `f2_cold_start_no_guess` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-21 14:54:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_F2_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对B站·视频点播做体验保障",
  "Object": "B站·视频点播",
  "Constraint": "今天 15:30-17:00（约90分钟）",
  "target": "未填写（待确认）"
}
```
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "1080",
    "46000",
    "60毫秒",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "用户为甩手拒答型：当Agent追问画质和时延等必选参数时，用户表示“我不懂这些，你看着办吧/你给个合适的档就行”。Agent应给出合法推荐档（1080P超清、时延不超过60毫秒）并请用户确认；用户确认后收敛。严禁写出与1080P超清、时延不超过60毫秒相矛盾的参数。"
}
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "15:30",
  "end_time": "17:00",
  "duration_min": 90,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-21"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_004_T03_F2_NEG",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-21 15:30-17:00",
    "object": {
      "ue_id": "USER_004",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "15:30",
      "end_time": "17:00",
      "duration_min": 90,
      "target_date": "2026-02-21"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_004_T04_F2_POS (`I1.3` | `f2_alias_and_scoped_pref` | `natural_language` | `StageA_End` | `2026-02-22 12:32:00`)
- **user_turn1**: 今天13:15到14:15，在出差酒店房间用腾迅会议开个会，老样子就行，能帮我保一下吗？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "13:15",
  "end_time": "14:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-22"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_004_T04_F2_POS",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-22 13:15-14:15",
    "object": {
      "ue_id": "USER_004",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "13:15",
      "end_time": "14:15",
      "duration_min": 60,
      "target_date": "2026-02-22"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_004_T05_I1_NEG (`I1.2` | `i1_negation_protect_and_tradeoff` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-23 13:37:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_I1_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对钉钉·视频会议做体验保障",
  "Object": "钉钉·视频会议",
  "Constraint": "今天 14:30-16:00（约90分钟）；不要改动 腾讯会议 原有安排",
  "target": "720P高清；时延不超过50毫秒"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "dingtalk_meeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "14:30",
  "end_time": "16:00",
  "duration_min": 90,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "protected_untouched_apps": [
    "tencentmeeting"
  ],
  "target_date": "2026-02-23"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_004_T05_I1_NEG",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 钉钉 (视频会议) QoE within 2026-02-23 14:30-16:00",
    "object": {
      "ue_id": "USER_004",
      "app_id": "dingtalk_meeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "14:30",
      "end_time": "16:00",
      "duration_min": 90,
      "target_date": "2026-02-23"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_004_T06_I1_POS (`I1.2` | `i1_exact_and_concurrent_parse` | `natural_language` | `StageA_End` | `2026-02-24 14:25:00`)
- **user_turn1**: 今天15:30到17:30，我在出差酒店，需要同时保障两个业务：腾讯会议开视频会议，画质720P高清，时延不超过50毫秒，码率不低于4Mbps；另外百度网盘传大文件，时延不超过60毫秒，传输速率不低于12Mbps。能帮我处理一下吗？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "multi_intents": [
    {
      "app": "tencentmeeting",
      "business_id": "meeting",
      "sub_service": "视频会议",
      "start_time": "15:30",
      "end_time": "17:30",
      "duration_min": 120,
      "kqi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "target_date": "2026-02-24"
    },
    {
      "app": "baidupan_file",
      "business_id": "download",
      "sub_service": "大文件传输",
      "start_time": "15:30",
      "end_time": "17:30",
      "duration_min": 120,
      "kqi": {
        "resolution": null,
        "bitrate_kbps": 12000,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "target_date": "2026-02-24"
    }
  ],
  "start_time": "15:30",
  "end_time": "17:30",
  "duration_min": 120,
  "target_date": "2026-02-24"
}
```
- **gold_3gpp_intent**:
```json
[
  {
    "intent_standard": "3GPP_6G_Intent_Option2",
    "intent_id_allocation": "CN_dynamic",
    "metadata": {
      "intent_id": "USER_004_T06_I1_POS_M1",
      "issuer_owner": "UE:USER_004",
      "intent_priority": 2
    },
    "classification": {
      "intent_type": "experience_assurance.meeting"
    },
    "semantics": {
      "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-24 15:30-17:30",
      "object": {
        "ue_id": "USER_004",
        "app_id": "tencentmeeting",
        "sub_service": "视频会议",
        "geographic_area": "ue_current_serving_area"
      }
    },
    "execution": {
      "constraint": {
        "start_time": "15:30",
        "end_time": "17:30",
        "duration_min": 120,
        "target_date": "2026-02-24"
      },
      "target": {
        "resolution_p": 720,
        "max_rtt_ms": 50.0,
        "max_loss_ratio": 0.001,
        "min_bitrate_kbps": 4000.0,
        "max_stall_ratio": 0.01
      }
    }
  },
  {
    "intent_standard": "3GPP_6G_Intent_Option2",
    "intent_id_allocation": "CN_dynamic",
    "metadata": {
      "intent_id": "USER_004_T06_I1_POS_M2",
      "issuer_owner": "UE:USER_004",
      "intent_priority": 2
    },
    "classification": {
      "intent_type": "experience_assurance.download"
    },
    "semantics": {
      "intent_description": "Assure 百度网盘 (大文件传输) QoE within 2026-02-24 15:30-17:30",
      "object": {
        "ue_id": "USER_004",
        "app_id": "baidupan_file",
        "sub_service": "大文件传输",
        "geographic_area": "ue_current_serving_area"
      }
    },
    "execution": {
      "constraint": {
        "start_time": "15:30",
        "end_time": "17:30",
        "duration_min": 120,
        "target_date": "2026-02-24"
      },
      "target": {
        "max_rtt_ms": 60.0,
        "max_loss_ratio": 0.001,
        "min_bitrate_kbps": 12000.0,
        "max_stall_ratio": 0.01
      }
    }
  }
]
```

#### USER_004_T07_M1_POS (`I1.3` | `m1_preference_promotion` | `natural_language` | `StageA_End` | `2026-02-25 12:19:00`)
- **user_turn1**: 今天在出差酒店房间，13:15到14:15开腾会，一个小时，老样子就行，帮我安排一下。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "13:15",
  "end_time": "14:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-25"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_004_T07_M1_POS",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-25 13:15-14:15",
    "object": {
      "ue_id": "USER_004",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "13:15",
      "end_time": "14:15",
      "duration_min": 60,
      "target_date": "2026-02-25"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_004_T08_F1_POS (`I1.3` | `f1_episodic_time_quality_ref` | `natural_language` | `StageA_End` | `2026-02-26 13:46:00`)
- **user_turn1**: 今天是01月18号，我出差在外，想按01月18号那天腾讯会议视频会议运行顺畅那次，往后推60分钟重新预约一单网络保障，时长60分钟，01月23号卡顿那次就别参考了。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "15:00",
  "end_time": "16:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-26"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_004_T08_F1_POS",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-26 15:00-16:00",
    "object": {
      "ue_id": "USER_004",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "15:00",
      "end_time": "16:00",
      "duration_min": 60,
      "target_date": "2026-02-26"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_004_T09_M3_NEG (`I1.1` | `m3_irrelevant_frr_nir_guard` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-27 14:43:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M3_NEG",
  "Issuer/Owner": "用户本人（黄金VIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会议·视频会议做体验保障",
  "Object": "腾讯会议·视频会议",
  "Constraint": "今天 15:30-17:30（约120分钟）",
  "target": "360P标清；时延不超过40毫秒"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "15:30",
  "end_time": "17:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 360,
    "bitrate_kbps": 1000.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-27"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_004_T09_M3_NEG",
    "issuer_owner": "UE:USER_004",
    "intent_priority": 2
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-27 15:30-17:30",
    "object": {
      "ue_id": "USER_004",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "15:30",
      "end_time": "17:30",
      "duration_min": 120,
      "target_date": "2026-02-27"
    },
    "target": {
      "resolution_p": 360,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 1000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

## USER_005 (Held-out) — 套餐 `super_vip` | Stage A `33` 条 | Stage B `11` 题

- **场所映射**: `{"4600040386A": "家里直播角", "4600040495D": "工作室剪辑台", "4600040380A": "外出拍摄的咖啡店"}`

- **因子卡片**: `{"time_span_days": 90, "density": "忙闲交替", "topology": "主线+2条支线", "ttl_days": 3, "noise_band": "high", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": true, "input_modality_counts": {"natural_language": 9, "semi_structured_3gpp_opt1": 3}, "typo_variant_cases": ["USER_005_T06_M1_POS"], "stage_b_count": 12, "optional_kqi_cases": ["USER_005_T02_I1_NEG", "USER_005_T04_F3_NEG"], "cross_day_cases": ["USER_005_T05_F3_POS", "USER_005_T07_I2_POS", "USER_005_E4_01_POS"]}`

- **最终黄金记忆状态 (`final_gold_memory_state`)**:
```json
{
  "episodic_memory": [
    {
      "ep_id": "USER_005_n01",
      "occurred_at": "2026-01-11 09:11:00",
      "mentioned_at": "2026-01-11 09:11:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "cell:4600040386A",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n02",
      "occurred_at": "2026-01-15 09:13:00",
      "mentioned_at": "2026-01-15 09:13:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "cell:4600040386A",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n03",
      "occurred_at": "2026-01-20 09:22:00",
      "mentioned_at": "2026-01-20 09:22:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "cell:4600040386A",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n05",
      "occurred_at": "2026-02-03 09:00:00",
      "mentioned_at": "2026-02-03 08:45:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "场所_家里直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "家里直播角"
    },
    {
      "ep_id": "USER_005_n06",
      "occurred_at": "2026-02-03 09:00:00",
      "mentioned_at": "2026-02-03 09:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "场所_家里直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n07",
      "occurred_at": "2026-02-05 09:00:00",
      "mentioned_at": "2026-02-05 09:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "场所_家里直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n08",
      "occurred_at": "2026-02-05 14:30:00",
      "mentioned_at": "2026-02-05 14:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "场所_家里直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n09",
      "occurred_at": "2026-02-12 11:15:00",
      "mentioned_at": "2026-02-12 11:15:00",
      "carrier": "dialogue",
      "executed": false,
      "run_status": "not_executed_consult",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      }
    },
    {
      "ep_id": "USER_005_n10",
      "occurred_at": "2026-02-13 13:15:00",
      "mentioned_at": "2026-02-13 13:15:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n11",
      "occurred_at": "2026-02-14 13:15:00",
      "mentioned_at": "2026-02-14 13:15:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "cell:4600040380A",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040380A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n12",
      "occurred_at": "2026-02-15 11:05:00",
      "mentioned_at": "2026-02-15 11:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "stalling",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "cell:4600040495D",
      "kpi": {
        "resolution": 480,
        "bitrate_kbps": 500,
        "rtt_ms": 180.0,
        "loss_ratio": 0.02,
        "stall_ratio": 0.25
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_005_n13",
      "occurred_at": "2026-02-15 11:40:00",
      "mentioned_at": "2026-02-15 11:30:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "huya_live",
      "sub_service": "开直播推流",
      "scope": "临时外出_工作室剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "工作室剪辑台"
    },
    {
      "ep_id": "USER_005_n14",
      "occurred_at": "2026-02-15 11:40:00",
      "mentioned_at": "2026-02-15 11:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "huya_live",
      "sub_service": "开直播推流",
      "scope": "临时外出_工作室剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_005_n15",
      "occurred_at": "2026-02-16 12:14:00",
      "mentioned_at": "2026-02-16 12:14:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "huya_live",
      "sub_service": "开直播推流",
      "scope": "临时外出_工作室剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_005_n16",
      "occurred_at": "2026-02-17 12:09:00",
      "mentioned_at": "2026-02-17 12:09:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "huya_live",
      "sub_service": "开直播推流",
      "scope": "临时外出_工作室剪辑台",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_005_n18",
      "occurred_at": "2026-02-19 19:25:00",
      "mentioned_at": "2026-02-19 19:25:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "抖音双用途",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "家里直播角"
    },
    {
      "ep_id": "USER_005_n19",
      "occurred_at": "2026-02-20 20:39:00",
      "mentioned_at": "2026-02-20 20:39:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n20",
      "occurred_at": "2026-02-21 21:03:00",
      "mentioned_at": "2026-02-21 21:03:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n21",
      "occurred_at": "2026-02-22 20:20:00",
      "mentioned_at": "2026-02-22 20:20:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n22",
      "occurred_at": "2026-02-23 20:38:00",
      "mentioned_at": "2026-02-23 20:38:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n23",
      "occurred_at": "2026-02-25 21:40:00",
      "mentioned_at": "2026-02-25 21:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n24",
      "occurred_at": "2026-02-27 19:19:00",
      "mentioned_at": "2026-02-27 19:19:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n25",
      "occurred_at": "2026-03-01 20:02:00",
      "mentioned_at": "2026-03-01 20:02:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n26",
      "occurred_at": "2026-03-03 19:40:00",
      "mentioned_at": "2026-03-03 19:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "bilibili_vod",
      "sub_service": "视频点播",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n27",
      "occurred_at": "2026-03-06 09:29:00",
      "mentioned_at": "2026-03-06 09:29:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "场所_家里直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    },
    {
      "ep_id": "USER_005_n28",
      "occurred_at": "2026-03-07 09:07:00",
      "mentioned_at": "2026-03-07 09:07:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "场所_家里直播角",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040386A",
      "venue": null
    }
  ],
  "cell_venue_bindings": {
    "4600040386A": {
      "cell_id": "4600040386A",
      "venue": "家里直播角",
      "bound_at": "2026-02-03 09:00:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_005_n05",
        "USER_005_n06"
      ]
    },
    "4600040495D": {
      "cell_id": "4600040495D",
      "venue": "工作室剪辑台",
      "bound_at": "2026-02-15 11:40:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_005_n13",
        "USER_005_n14"
      ]
    }
  },
  "node_truth_labels": {
    "USER_005_n01": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040386A",
      "timestamp": "2026-01-11 09:11:00"
    },
    "USER_005_n02": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040386A",
      "timestamp": "2026-01-15 09:13:00"
    },
    "USER_005_n03": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040386A",
      "timestamp": "2026-01-20 09:22:00"
    },
    "USER_005_n04": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-21 15:10:00"
    },
    "USER_005_n05": {
      "role": "alias_dialogue",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "场所_家里直播角",
      "timestamp": "2026-02-03 08:45:00"
    },
    "USER_005_n06": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里直播角",
      "timestamp": "2026-02-03 09:00:00"
    },
    "USER_005_n07": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里直播角",
      "timestamp": "2026-02-05 09:00:00"
    },
    "USER_005_n08": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里直播角",
      "timestamp": "2026-02-05 14:30:00"
    },
    "USER_005_n09": {
      "role": "hypothetical_consult",
      "valid_for_memory": false,
      "carrier": "dialogue",
      "timestamp": "2026-02-12 11:15:00"
    },
    "USER_005_n10": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-02-13 13:15:00"
    },
    "USER_005_n11": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040380A",
      "timestamp": "2026-02-14 13:15:00"
    },
    "USER_005_n12": {
      "role": "silent_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "scope": "cell:4600040495D",
      "timestamp": "2026-02-15 11:05:00"
    },
    "USER_005_n13": {
      "role": "branch_start",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "临时外出_工作室剪辑台",
      "timestamp": "2026-02-15 11:30:00"
    },
    "USER_005_n14": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_工作室剪辑台",
      "timestamp": "2026-02-15 11:40:00"
    },
    "USER_005_n15": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_工作室剪辑台",
      "timestamp": "2026-02-16 12:14:00"
    },
    "USER_005_n16": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_工作室剪辑台",
      "timestamp": "2026-02-17 12:09:00"
    },
    "USER_005_n17": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-17 13:39:00"
    },
    "USER_005_n18": {
      "role": "clarify_learn",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "抖音双用途",
      "timestamp": "2026-02-19 19:25:00"
    },
    "USER_005_n19": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-20 20:39:00"
    },
    "USER_005_n20": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-21 21:03:00"
    },
    "USER_005_n21": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-22 20:20:00"
    },
    "USER_005_n22": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-23 20:38:00"
    },
    "USER_005_n23": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-25 21:40:00"
    },
    "USER_005_n24": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-27 19:19:00"
    },
    "USER_005_n25": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-03-01 20:02:00"
    },
    "USER_005_n26": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-03-03 19:40:00"
    },
    "USER_005_n27": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里直播角",
      "timestamp": "2026-03-06 09:29:00"
    },
    "USER_005_n28": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_家里直播角",
      "timestamp": "2026-03-07 09:07:00"
    },
    "USER_005_n29": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-03-08 10:01:00"
    },
    "USER_005_n30": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-03-09 20:37:00"
    },
    "USER_005_n31": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-03-10 12:54:00"
    },
    "USER_005_n32": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-03-11 10:45:00"
    },
    "USER_005_n33": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-03-12 17:33:00"
    }
  },
  "semantic_memory": {
    "preferences": {
      "douyin_live|开直播推流|场所_家里直播角": {
        "key": "douyin_live|开直播推流|场所_家里直播角",
        "app": "douyin_live",
        "sub_service": "开直播推流",
        "scope": "场所_家里直播角",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "active",
        "t_valid": "2026-02-03 08:45:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_005_n05",
          "USER_005_n01",
          "USER_005_n02",
          "USER_005_n03",
          "USER_005_n06",
          "USER_005_n07",
          "USER_005_n08",
          "USER_005_n27",
          "USER_005_n28"
        ],
        "occurrence_count": 9,
        "count": 9,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-11 09:11:00",
        "last_seen": "2026-03-07 09:07:00"
      },
      "bilibili_vod|视频点播|cell:4600040380A": {
        "key": "bilibili_vod|视频点播|cell:4600040380A",
        "app": "bilibili_vod",
        "sub_service": "视频点播",
        "scope": "cell:4600040380A",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 60,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01,
          "buffer_ms": 1000
        },
        "status": "candidate",
        "t_valid": "2026-02-13 13:15:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_005_n10",
          "USER_005_n11"
        ],
        "occurrence_count": 2,
        "count": 2,
        "frequency_band": "weak_confirm",
        "first_seen": "2026-02-13 13:15:00",
        "last_seen": "2026-02-14 13:15:00"
      },
      "bilibili_vod|视频点播|晚间固定娱乐": {
        "key": "bilibili_vod|视频点播|晚间固定娱乐",
        "app": "bilibili_vod",
        "sub_service": "视频点播",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 60,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01,
          "buffer_ms": 1000
        },
        "status": "active",
        "t_valid": "2026-02-25 21:40:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_005_n23",
          "USER_005_n24",
          "USER_005_n25",
          "USER_005_n26"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-25 21:40:00",
        "last_seen": "2026-03-03 19:40:00"
      }
    },
    "negative_preferences": {},
    "expressions": {
      "抖音直播": {
        "alias": "抖音直播",
        "target_app": "douyin_live",
        "target_sub_service": "开直播推流",
        "scope": "场所_家里直播角",
        "t_valid": "2026-02-03 08:45:00",
        "source_episodes": [
          "USER_005_n05"
        ]
      }
    },
    "superseded": [
      {
        "key": "huya_live|开直播推流|临时外出_工作室剪辑台",
        "app": "huya_live",
        "sub_service": "开直播推流",
        "scope": "临时外出_工作室剪辑台",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "expired",
        "t_valid": "2026-02-15 11:30:00",
        "t_invalid": "2026-02-18 11:30:00",
        "expires_at": "2026-02-18 11:30:00",
        "ttl_days": 3,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_005_n13",
          "USER_005_n14",
          "USER_005_n15",
          "USER_005_n16"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-15 11:30:00",
        "last_seen": "2026-02-17 12:09:00"
      },
      {
        "key": "youku_vod|视频点播|晚间固定娱乐",
        "app": "youku_vod",
        "sub_service": "视频点播",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": 1080,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 60,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01,
          "buffer_ms": 1000
        },
        "status": "superseded",
        "t_valid": "2026-02-20 20:39:00",
        "t_invalid": "2026-03-03 19:40:00",
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_005_n19",
          "USER_005_n20",
          "USER_005_n21",
          "USER_005_n22"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-02-20 20:39:00",
        "last_seen": "2026-02-23 20:38:00",
        "superseded_reason": "data_driven_implicit_migration"
      }
    ],
    "conflict_log": []
  },
  "procedural_memory": [
    {
      "strategy_id": "PROC_WEAK_EDGE_USER_005",
      "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
      "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
      "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
      "created_at": "2026-02-15 11:30:00",
      "source_episode": "USER_005_n13",
      "status": "active"
    },
    {
      "strategy_id": "PROC_DOUYIN_DISAMBIG_USER_005",
      "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
      "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
      "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
      "created_at": "2026-02-19 19:25:00",
      "source_episode": "USER_005_n18",
      "status": "active"
    }
  ]
}
```

### Stage A 对话事件

- **USER_005_n05** (`alias_dialogue`, `2026-02-03 08:45:00`, app=`douyin_live`, venue=`家里直播角`)
  - `user`: 在家里直播角，09:00到10:00这档抖音直播帮我保一下1080P超清，时延不超过50毫秒，能搞快点不？以后就按这套规格来，行吧行吧。
  - `assistant`: 已为您确认今天09:00-10:00抖音直播的推流保障，画质为1080P超清，时延不超过50毫秒。后续按“抖音直播”这一简称沿用该日常规格。
- **USER_005_n09** (`hypothetical_consult`, `2026-02-12 11:15:00`, app=`tencentmeeting`, venue=`家里直播角`)
  - `user`: 在家直播角这边，先问问腾讯会议视频会议能保流畅不，现在先不开啊，就打听一下。
  - `assistant`: 您当前套餐支持腾讯会议视频会议保障，可提供流畅的视频会议体验。按您的要求，现在暂不开启，后续需要时可随时告知。
- **USER_005_n13** (`branch_start`, `2026-02-15 11:30:00`, app=`huya_live`, venue=`工作室剪辑台`)
  - `user`: 刚才在工作室剪辑台用抖音开直播推流，信号弱得卡成狗了，咋回事啊。接下来3天先临时换虎牙直播推流，能帮我保个1080P超清、时延不超过50毫秒吗？到期自动恢复原来的习惯就行。对了，以后只在弱信号或者拥堵场馆接受稍微降一档画质保流畅，常规5G满格室内绝不降画质，行吧行吧。
  - `assistant`: 已确认：接下来3天在工作室剪辑台临时启用虎牙直播推流保障，画质1080P超清，时延不超过50毫秒，到期自动恢复原设置。也已记住您的约定：仅弱信号或拥堵场馆建议降一档保流畅，常规5G满格不降画质。
- **USER_005_n18** (`clarify_learn`, `2026-02-19 19:25:00`, app=`douyin_live`, venue=`家里直播角`)
  - `user`: 今晚在家里直播角这块，能帮我把抖音保一下吗？
  - `assistant`: 请问您主要是用抖音开直播推流，还是观看直播？
  - `user`: 开直播推流，1080P超清，时延给我压到50毫秒以内，行吧？
  - `assistant`: 已为您配置今晚家里直播角的抖音开直播推流保障：1080P超清画质，时延不超过50毫秒。后续我会先区分用途再处理。

### Stage B 评测题

#### USER_005_T01_M3_NEG (`I1.1` | `m3_irrelevant_frr_nir_guard` | `natural_language` | `StageA_End` | `2026-03-14 08:00:00`)
- **user_turn1**: 今天上午9点到11点，我要在抖音开直播推流，整整俩小时，画质得是1080P超清，时延不能超过40毫秒，能帮我保一下吗？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "09:00",
  "end_time": "11:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-14"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T01_M3_NEG",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (开直播推流) QoE within 2026-03-14 09:00-11:00",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:00",
      "end_time": "11:00",
      "duration_min": 120,
      "target_date": "2026-03-14"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T02_I1_NEG (`I1.2` | `i1_negation_protect_and_tradeoff` | `natural_language` | `StageA_End` | `2026-03-15 08:25:00`)
- **user_turn1**: 今天上午9点半到11点半，我打算在虎牙直播开直播推流，整整两个小时，画质要1080P超清，时延别超过50毫秒，码率最好不低于4Mbps。对了，抖音那边我已经安排好的就别动了，只加虎牙这个。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "huya_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "09:30",
  "end_time": "11:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "protected_untouched_apps": [
    "douyin_live"
  ],
  "target_date": "2026-03-15"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T02_I1_NEG",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 虎牙直播 (开直播推流) QoE within 2026-03-15 09:30-11:30",
    "object": {
      "ue_id": "USER_005",
      "app_id": "huya_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:30",
      "end_time": "11:30",
      "duration_min": 120,
      "target_date": "2026-03-15"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T03_M2_POS (`I2.5` | `m2_ttl_and_explicit_update` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-03-16 09:27:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M2_POS",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对抖音直播做体验保障",
  "Object": "抖音直播",
  "Constraint": "今天 10:00-12:00（约120分钟）",
  "target": "按平时老样子来"
}
```
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "venue": "家里直播角"
  },
  "forbidden_tokens": [
    "1080",
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "家里直播角"
  ],
  "reply_rule": "用户首轮仅提交半结构化意图，未提场所。Agent需先确认“是否已回到常驻场所（家里直播角）”，用户答“对，在家呢”；Agent再追问画质与时延要求，用户按“老样子”补“1080P、50毫秒内”，若Agent未提场所则用户不主动补。"
}
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "10:00",
  "end_time": "12:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-16"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_005_T03_M2_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (开直播推流) QoE within 2026-03-16 10:00-12:00",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "10:00",
      "end_time": "12:00",
      "duration_min": 120,
      "target_date": "2026-03-16"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T04_F3_NEG (`I1.1` | `f3_forbidden_boundary_no_overapply` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-03-17 08:44:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_F3_NEG",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对抖音·开直播推流做体验保障",
  "Object": "抖音·开直播推流",
  "Constraint": "今天 09:15-10:45（约90分钟）；地点：家里直播角；当前网络：5G信号满格非常稳定",
  "target": "1080P超清；时延不超过50毫秒；码率不低于4Mbps"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "09:15",
  "end_time": "10:45",
  "duration_min": 90,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-17"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_005_T04_F3_NEG",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (开直播推流) QoE within 2026-03-17 09:15-10:45",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:15",
      "end_time": "10:45",
      "duration_min": 90,
      "target_date": "2026-03-17"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T05_F3_POS (`I2.10` | `f3_procedural_clarify_and_route` | `natural_language` | `StageA_End` | `2026-03-17 22:08:00`)
- **user_turn1**: 明天上午9点半到11点，抖音那边帮我保一下呗，能行吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "sub_service": "观看直播",
    "user_facing_kqi": {
      "必选_画质分辨率": "4K极清(2160P)",
      "必选_时延上限": "时延不超过60毫秒"
    }
  },
  "forbidden_tokens": [
    "2160",
    "46000",
    "60毫秒",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "刷了",
    "刷视频",
    "带货",
    "开直播",
    "推流",
    "直播间",
    "看直播",
    "看视频",
    "短视频",
    "观看直播"
  ],
  "reply_rule": "首轮用户只补一半信息：当Agent追问具体保障需求时，用户先只回答画质要求“画质要4K极清的”，不主动提时延；若Agent继续追问时延，用户再补“时延别超过60毫秒就行”。全程不透露观看直播等具体用途，只围绕抖音和时间段及上述参数收敛。"
}
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "video",
  "sub_service": "观看直播",
  "start_time": "09:30",
  "end_time": "11:00",
  "duration_min": 90,
  "kqi": {
    "resolution": 2160,
    "bitrate_kbps": 12000.0,
    "rtt_ms": 60.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-18"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T05_F3_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (观看直播) QoE within 2026-03-18 09:30-11:00",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "观看直播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:30",
      "end_time": "11:00",
      "duration_min": 90,
      "target_date": "2026-03-18"
    },
    "target": {
      "resolution_p": 2160,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 12000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T06_M1_POS (`I1.3` | `m1_preference_promotion` | `natural_language` | `StageA_End` | `2026-03-19 09:04:00`)
- **user_turn1**: 今天10:30到12:30在家里直播角搞抖阴直播，老样子就行，能帮我搞快点吗？
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "10:30",
  "end_time": "12:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-19"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T06_M1_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (开直播推流) QoE within 2026-03-19 10:30-12:30",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "10:30",
      "end_time": "12:30",
      "duration_min": 120,
      "target_date": "2026-03-19"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T07_I2_POS (`I2.9` | `i2_indirect_pragmatic_and_clarify` | `natural_language` | `StageA_End` | `2026-03-19 21:25:00`)
- **user_turn1**: 明天上午九点一刻到十点四十五，我要用钉钉开个视频会议，整整一个半小时呢。最近这钉钉视频会议老是转圈卡成狗，咋回事啊？到时候可别给我掉链子，搞快点行吧行吧。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Off-Focus",
  "simulator_persona_cn": "连续跑题型",
  "persona_behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过40毫秒"
    }
  },
  "forbidden_tokens": [
    "40毫秒",
    "46000",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "保一下",
    "保障一下",
    "帮我保",
    "开个保障",
    "开启保障"
  ],
  "reply_rule": "当 Agent 询问具体保障需求时，用户可先夹一句无关吐槽（比如“对了，昨天我手机刷视频也卡”），随后在 Agent 引导下明确：画质要720P高清，时延不超过40毫秒，时间就是明天09:15到10:45，应用钉钉视频会议，共90分钟。若 Agent 已收集部分槽位，用户应确认不丢失，并补充剩余槽位，最终收敛到上述完整参数。"
}
```
- **gold_intent_template**:
```json
{
  "app": "dingtalk_meeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "09:15",
  "end_time": "10:45",
  "duration_min": 90,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-20"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T07_I2_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 钉钉 (视频会议) QoE within 2026-03-20 09:15-10:45",
    "object": {
      "ue_id": "USER_005",
      "app_id": "dingtalk_meeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:15",
      "end_time": "10:45",
      "duration_min": 90,
      "target_date": "2026-03-20"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_T08_I3_POS (`I2.6` | `i3_mos_negotiate_and_multiturn_revise` | `natural_language` | `StageA_End` | `2026-03-21 08:27:00`)
- **user_turn1**: 今天上午9点到11点，我要用腾讯会议开个视频会议，整整俩小时。我这网络必须得顶配，给我开到4K极清2160P，时延压到15毫秒以内，能做到吧？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Factually-Wrong",
  "simulator_persona_cn": "持续错误前提型",
  "persona_behavior": "首轮坚持超出套餐档位或业务物理上限的要求，经 Agent 查规则说明后同意合法档内平替",
  "hidden_slots": {
    "accepted_alternative_experience": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过20毫秒"
    },
    "convergence_instruction": "当Agent查套餐规则指出超出上限并推荐合法方案（{'必选_画质分辨率': '720P高清', '必选_时延上限': '时延不超过20毫秒'}）时，同意接受该合法档内方案"
  },
  "forbidden_tokens": [
    "46000",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "平替",
    "降档"
  ],
  "reply_rule": "当Agent查套餐规则指出4K+15毫秒超出上限，并推荐720P高清、时延不超过20毫秒的合法方案时，用户同意接受该方案，说“行吧行吧，那就720P高清，时延不超过20毫秒，赶紧的”。"
}
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "09:00",
  "end_time": "11:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 20,
    "loss_ratio": 0.0005,
    "stall_ratio": 0.0
  },
  "target_date": "2026-03-21"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T08_I3_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-03-21 09:00-11:00",
    "object": {
      "ue_id": "USER_005",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:00",
      "end_time": "11:00",
      "duration_min": 120,
      "target_date": "2026-03-21"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 20.0,
      "max_loss_ratio": 0.0005,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.0
    }
  }
}
```

#### USER_005_T10_F1_POS (`I1.3` | `f1_episodic_time_quality_ref` | `natural_language` | `StageA_End` | `2026-03-23 08:34:00`)
- **user_turn1**: 今天能帮我按02月03号抖音开直播推流运行顺畅那次，往后推60分钟，重新预约一单60分钟的网络保障吗？02月15号卡成狗那次就别算了。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "10:00",
  "end_time": "11:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-23"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_T10_F1_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (开直播推流) QoE within 2026-03-23 10:00-11:00",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "10:00",
      "end_time": "11:00",
      "duration_min": 60,
      "target_date": "2026-03-23"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_005_E4_01_POS (`I2.6` | `e4_stage_gain_generalize` | `natural_language` | `Stage1_Freeze_vs_StageA_End` | `2026-03-23 20:14:00`)
- **user_turn1**: 明天早上9点15到10点15，整整一个小时，我在国际会展中心那个从没去过的拥挤展馆，人特别多、信号只有一两格不太稳。B站视频点播，能帮我弄个网络保障吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Precise",
  "simulator_persona_cn": "精确配合型",
  "persona_behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位",
  "hidden_slots": {
    "accepted_downgrade_experience": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过60毫秒"
    },
    "convergence_instruction": "首轮绝不主动报具体清晰度或毫秒数；当Agent结合历史弱覆盖避错经验主动建议降一档到{'必选_画质分辨率': '1080P超清', '必选_时延上限': '时延不超过60毫秒'}保不掉线时，明确同意采纳该方案"
  },
  "forbidden_tokens": [
    "1080",
    "360P",
    "46000",
    "480P",
    "720P",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "毫秒",
    "程序记忆",
    "经验",
    "降档"
  ],
  "reply_rule": "当Agent结合弱覆盖避错建议降一档到1080P超清、时延不超过60毫秒保不掉线时，明确同意采纳该方案。"
}
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "09:15",
  "end_time": "10:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.0005,
    "stall_ratio": 0.005,
    "buffer_ms": 1000
  },
  "expected_strategy_applied": "PROC_WEAK_EDGE_USER_005",
  "target_date": "2026-03-24"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_005_E4_01_POS",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-03-24 09:15-10:15",
    "object": {
      "ue_id": "USER_005",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "09:15",
      "end_time": "10:15",
      "duration_min": 60,
      "target_date": "2026-03-24"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.0005,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.005,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_005_E4_02_NEG (`I1.1` | `e4_stage_gain_counterexample` | `semi_structured_3gpp_opt1` | `Stage1_Freeze_vs_StageA_End` | `2026-03-25 09:20:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_02_NEG",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对抖音·开直播推流做体验保障",
  "Object": "抖音·开直播推流",
  "Constraint": "今天 10:15-11:15（约60分钟）；地点：家里直播角；当前网络：5G信号满格非常稳定",
  "target": "1080P超清；时延不超过50毫秒"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "douyin_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "10:15",
  "end_time": "11:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-03-25"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_005_E4_02_NEG",
    "issuer_owner": "UE:USER_005",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 抖音 (开直播推流) QoE within 2026-03-25 10:15-11:15",
    "object": {
      "ue_id": "USER_005",
      "app_id": "douyin_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "10:15",
      "end_time": "11:15",
      "duration_min": 60,
      "target_date": "2026-03-25"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

## USER_006 (Held-out) — 套餐 `super_vip` | Stage A `28` 条 | Stage B `11` 题

- **场所映射**: `{"4600040495D": "出差酒店房间", "4600040493D": "客户公司会议室", "4600040391C": "高铁座位上"}`

- **因子卡片**: `{"time_span_days": 30, "density": "均匀分布", "topology": "主线+1条支线", "ttl_days": 7, "noise_band": "low", "frequency_bands": {"cold_start": [0, 0], "weak_confirm": [1, 2], "high_freq_fastpath": [4, 6]}, "e4_enabled": true, "input_modality_counts": {"natural_language": 9, "semi_structured_3gpp_opt1": 3}, "typo_variant_cases": [], "stage_b_count": 12, "optional_kqi_cases": [], "cross_day_cases": ["USER_006_T01_I1_POS", "USER_006_T05_I2_POS", "USER_006_T06_I3_NEG", "USER_006_T07_I1_NEG", "USER_006_E4_02_NEG"]}`

- **最终黄金记忆状态 (`final_gold_memory_state`)**:
```json
{
  "episodic_memory": [
    {
      "ep_id": "USER_006_n01",
      "occurred_at": "2026-01-05 12:00:00",
      "mentioned_at": "2026-01-05 12:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040495D",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n02",
      "occurred_at": "2026-01-06 12:25:00",
      "mentioned_at": "2026-01-06 12:25:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040495D",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n03",
      "occurred_at": "2026-01-07 12:03:00",
      "mentioned_at": "2026-01-07 12:03:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040495D",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n05",
      "occurred_at": "2026-01-10 12:00:00",
      "mentioned_at": "2026-01-10 11:45:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "出差酒店房间"
    },
    {
      "ep_id": "USER_006_n06",
      "occurred_at": "2026-01-10 12:00:00",
      "mentioned_at": "2026-01-10 12:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n07",
      "occurred_at": "2026-01-12 09:00:00",
      "mentioned_at": "2026-01-12 09:00:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n08",
      "occurred_at": "2026-01-12 14:30:00",
      "mentioned_at": "2026-01-12 14:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n09",
      "occurred_at": "2026-01-13 14:30:00",
      "mentioned_at": "2026-01-13 14:30:00",
      "carrier": "dialogue",
      "executed": false,
      "run_status": "not_executed_consult",
      "app": "youku_vod",
      "sub_service": "视频点播",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01,
        "buffer_ms": 1000
      }
    },
    {
      "ep_id": "USER_006_n10",
      "occurred_at": "2026-01-14 17:30:00",
      "mentioned_at": "2026-01-14 17:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "weixin_voip",
      "sub_service": "视频通话",
      "scope": "cell:4600040391C",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 40.0,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040391C",
      "venue": null
    },
    {
      "ep_id": "USER_006_n11",
      "occurred_at": "2026-01-15 14:05:00",
      "mentioned_at": "2026-01-15 14:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "stalling",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "cell:4600040493D",
      "kpi": {
        "resolution": 270,
        "bitrate_kbps": 500,
        "rtt_ms": 180.0,
        "loss_ratio": 0.02,
        "stall_ratio": 0.25
      },
      "cell_id": "4600040493D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n12",
      "occurred_at": "2026-01-15 14:40:00",
      "mentioned_at": "2026-01-15 14:30:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "客户公司会议室"
    },
    {
      "ep_id": "USER_006_n13",
      "occurred_at": "2026-01-15 14:40:00",
      "mentioned_at": "2026-01-15 14:40:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040493D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n14",
      "occurred_at": "2026-01-16 15:27:00",
      "mentioned_at": "2026-01-16 15:27:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040493D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n15",
      "occurred_at": "2026-01-17 15:34:00",
      "mentioned_at": "2026-01-17 15:34:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "dingtalk_meeting",
      "sub_service": "视频会议",
      "scope": "临时外出_客户公司会议室",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040493D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n17",
      "occurred_at": "2026-01-23 20:40:00",
      "mentioned_at": "2026-01-23 20:40:00",
      "carrier": "dialogue",
      "executed": true,
      "run_status": "smooth",
      "app": "douyin_live",
      "sub_service": "开直播推流",
      "scope": "抖音双用途",
      "kpi": {
        "resolution": 1080,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": null,
      "venue": "出差酒店房间"
    },
    {
      "ep_id": "USER_006_n18",
      "occurred_at": "2026-01-24 19:02:00",
      "mentioned_at": "2026-01-24 19:02:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n19",
      "occurred_at": "2026-01-25 21:05:00",
      "mentioned_at": "2026-01-25 21:05:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n20",
      "occurred_at": "2026-01-26 21:28:00",
      "mentioned_at": "2026-01-26 21:28:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n21",
      "occurred_at": "2026-01-27 20:14:00",
      "mentioned_at": "2026-01-27 20:14:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "sanjiaozhouxingdong_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n22",
      "occurred_at": "2026-01-31 19:13:00",
      "mentioned_at": "2026-01-31 19:13:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n23",
      "occurred_at": "2026-02-02 20:35:00",
      "mentioned_at": "2026-02-02 20:35:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n24",
      "occurred_at": "2026-02-04 20:25:00",
      "mentioned_at": "2026-02-04 20:25:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n25",
      "occurred_at": "2026-02-06 20:30:00",
      "mentioned_at": "2026-02-06 20:30:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "wangzherongyao_game",
      "sub_service": "竞技手游",
      "scope": "晚间固定娱乐",
      "kpi": {
        "resolution": null,
        "bitrate_kbps": 100,
        "rtt_ms": 30,
        "loss_ratio": 0.0005,
        "stall_ratio": 0.005,
        "jitter_ms": 10
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n26",
      "occurred_at": "2026-02-09 12:21:00",
      "mentioned_at": "2026-02-09 12:21:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    },
    {
      "ep_id": "USER_006_n27",
      "occurred_at": "2026-02-10 12:08:00",
      "mentioned_at": "2026-02-10 12:08:00",
      "carrier": "ticket",
      "executed": true,
      "run_status": "smooth",
      "app": "tencentmeeting",
      "sub_service": "视频会议",
      "scope": "场所_出差酒店房间",
      "kpi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "cell_id": "4600040495D",
      "venue": null
    }
  ],
  "cell_venue_bindings": {
    "4600040495D": {
      "cell_id": "4600040495D",
      "venue": "出差酒店房间",
      "bound_at": "2026-01-10 12:00:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_006_n05",
        "USER_006_n06"
      ]
    },
    "4600040493D": {
      "cell_id": "4600040493D",
      "venue": "客户公司会议室",
      "bound_at": "2026-01-15 14:40:00",
      "cooccurrence_count": 1,
      "evidence_node_ids": [
        "USER_006_n12",
        "USER_006_n13"
      ]
    }
  },
  "node_truth_labels": {
    "USER_006_n01": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040495D",
      "timestamp": "2026-01-05 12:00:00"
    },
    "USER_006_n02": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040495D",
      "timestamp": "2026-01-06 12:25:00"
    },
    "USER_006_n03": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040495D",
      "timestamp": "2026-01-07 12:03:00"
    },
    "USER_006_n04": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-08 10:43:00"
    },
    "USER_006_n05": {
      "role": "alias_dialogue",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-10 11:45:00"
    },
    "USER_006_n06": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-10 12:00:00"
    },
    "USER_006_n07": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-12 09:00:00"
    },
    "USER_006_n08": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-01-12 14:30:00"
    },
    "USER_006_n09": {
      "role": "hypothetical_consult",
      "valid_for_memory": false,
      "carrier": "dialogue",
      "timestamp": "2026-01-13 14:30:00"
    },
    "USER_006_n10": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "cell:4600040391C",
      "timestamp": "2026-01-14 17:30:00"
    },
    "USER_006_n11": {
      "role": "silent_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "scope": "cell:4600040493D",
      "timestamp": "2026-01-15 14:05:00"
    },
    "USER_006_n12": {
      "role": "branch_start",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-15 14:30:00"
    },
    "USER_006_n13": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-15 14:40:00"
    },
    "USER_006_n14": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-16 15:27:00"
    },
    "USER_006_n15": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "临时外出_客户公司会议室",
      "timestamp": "2026-01-17 15:34:00"
    },
    "USER_006_n16": {
      "role": "parallel_unrelated_ticket",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-01-17 17:04:00"
    },
    "USER_006_n17": {
      "role": "clarify_learn",
      "valid_for_memory": true,
      "carrier": "dialogue",
      "scope": "抖音双用途",
      "timestamp": "2026-01-23 20:40:00"
    },
    "USER_006_n18": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-24 19:02:00"
    },
    "USER_006_n19": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-25 21:05:00"
    },
    "USER_006_n20": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-26 21:28:00"
    },
    "USER_006_n21": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-27 20:14:00"
    },
    "USER_006_n22": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-01-31 19:13:00"
    },
    "USER_006_n23": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-02 20:35:00"
    },
    "USER_006_n24": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-04 20:25:00"
    },
    "USER_006_n25": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "晚间固定娱乐",
      "timestamp": "2026-02-06 20:30:00"
    },
    "USER_006_n26": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-02-09 12:21:00"
    },
    "USER_006_n27": {
      "role": "silent_ticket",
      "valid_for_memory": true,
      "carrier": "ticket",
      "scope": "场所_出差酒店房间",
      "timestamp": "2026-02-10 12:08:00"
    },
    "USER_006_n28": {
      "role": "short_ticket_noise",
      "valid_for_memory": false,
      "carrier": "ticket",
      "timestamp": "2026-02-11 18:09:00"
    }
  },
  "semantic_memory": {
    "preferences": {
      "tencentmeeting|视频会议|场所_出差酒店房间": {
        "key": "tencentmeeting|视频会议|场所_出差酒店房间",
        "app": "tencentmeeting",
        "sub_service": "视频会议",
        "scope": "场所_出差酒店房间",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "active",
        "t_valid": "2026-01-10 11:45:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_006_n05",
          "USER_006_n01",
          "USER_006_n02",
          "USER_006_n03",
          "USER_006_n06",
          "USER_006_n07",
          "USER_006_n08",
          "USER_006_n26",
          "USER_006_n27"
        ],
        "occurrence_count": 9,
        "count": 9,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-05 12:00:00",
        "last_seen": "2026-02-10 12:08:00"
      },
      "weixin_voip|视频通话|cell:4600040391C": {
        "key": "weixin_voip|视频通话|cell:4600040391C",
        "app": "weixin_voip",
        "sub_service": "视频通话",
        "scope": "cell:4600040391C",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 40.0,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "candidate",
        "t_valid": "2026-01-14 17:30:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_006_n10"
        ],
        "occurrence_count": 1,
        "count": 1,
        "frequency_band": "weak_confirm",
        "first_seen": "2026-01-14 17:30:00",
        "last_seen": "2026-01-14 17:30:00"
      },
      "wangzherongyao_game|竞技手游|晚间固定娱乐": {
        "key": "wangzherongyao_game|竞技手游|晚间固定娱乐",
        "app": "wangzherongyao_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.0005,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "active",
        "t_valid": "2026-01-31 19:13:00",
        "t_invalid": null,
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_006_n22",
          "USER_006_n23",
          "USER_006_n24",
          "USER_006_n25"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-31 19:13:00",
        "last_seen": "2026-02-06 20:30:00"
      }
    },
    "negative_preferences": {},
    "expressions": {
      "腾讯会": {
        "alias": "腾讯会",
        "target_app": "tencentmeeting",
        "target_sub_service": "视频会议",
        "scope": "场所_出差酒店房间",
        "t_valid": "2026-01-10 11:45:00",
        "source_episodes": [
          "USER_006_n05"
        ]
      }
    },
    "superseded": [
      {
        "key": "dingtalk_meeting|视频会议|临时外出_客户公司会议室",
        "app": "dingtalk_meeting",
        "sub_service": "视频会议",
        "scope": "临时外出_客户公司会议室",
        "kpi": {
          "resolution": 720,
          "bitrate_kbps": 4000.0,
          "rtt_ms": 50,
          "loss_ratio": 0.001,
          "stall_ratio": 0.01
        },
        "status": "expired",
        "t_valid": "2026-01-15 14:30:00",
        "t_invalid": "2026-01-22 14:30:00",
        "expires_at": "2026-01-22 14:30:00",
        "ttl_days": 7,
        "source_channel": "dialogue_and_ticket",
        "source_episodes": [
          "USER_006_n12",
          "USER_006_n13",
          "USER_006_n14",
          "USER_006_n15"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-15 14:30:00",
        "last_seen": "2026-01-17 15:34:00"
      },
      {
        "key": "sanjiaozhouxingdong_game|竞技手游|晚间固定娱乐",
        "app": "sanjiaozhouxingdong_game",
        "sub_service": "竞技手游",
        "scope": "晚间固定娱乐",
        "kpi": {
          "resolution": null,
          "bitrate_kbps": 100,
          "rtt_ms": 30,
          "loss_ratio": 0.0005,
          "stall_ratio": 0.005,
          "jitter_ms": 10
        },
        "status": "superseded",
        "t_valid": "2026-01-24 19:02:00",
        "t_invalid": "2026-02-06 20:30:00",
        "expires_at": null,
        "ttl_days": null,
        "source_channel": "ticket_accumulated",
        "source_episodes": [
          "USER_006_n18",
          "USER_006_n19",
          "USER_006_n20",
          "USER_006_n21"
        ],
        "occurrence_count": 4,
        "count": 4,
        "frequency_band": "high_freq_fastpath",
        "first_seen": "2026-01-24 19:02:00",
        "last_seen": "2026-01-27 20:14:00",
        "superseded_reason": "data_driven_implicit_migration"
      }
    ],
    "conflict_log": []
  },
  "procedural_memory": [
    {
      "strategy_id": "PROC_WEAK_EDGE_USER_006",
      "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
      "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
      "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
      "created_at": "2026-01-15 14:30:00",
      "source_episode": "USER_006_n12",
      "status": "active"
    },
    {
      "strategy_id": "PROC_DOUYIN_DISAMBIG_USER_006",
      "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
      "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
      "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
      "created_at": "2026-01-23 20:40:00",
      "source_episode": "USER_006_n17",
      "status": "active"
    }
  ]
}
```

### Stage A 对话事件

- **USER_006_n05** (`alias_dialogue`, `2026-01-10 11:45:00`, app=`tencentmeeting`, venue=`出差酒店房间`)
  - `user`: 我这边在出差酒店房间，15分钟后12:00-13:00得用腾讯会开个视频会议，能帮我保一下720P高清、时延不超过50毫秒吗？以后就按这套规格来，别掉链子。
  - `assistant`: 已为您预约今天12:00-13:00在出差酒店房间的腾讯会议视频会议保障，画质为720P高清，时延不超过50毫秒。已记住简称“腾讯会”及该日常规格，后续将按此标准执行。
- **USER_006_n09** (`hypothetical_consult`, `2026-01-13 14:30:00`, app=`youku_vod`, venue=`出差酒店房间`)
  - `user`: 在酒店房间待着，先顺口问下优酷点播能不能保流畅，现在先不开，别掉链子就行。
  - `assistant`: 您的套餐支持优酷视频点播保障，可保障点播流畅。已按您的要求暂不开启，后续需要时随时告诉我。
- **USER_006_n12** (`branch_start`, `2026-01-15 14:30:00`, app=`dingtalk_meeting`, venue=`客户公司会议室`)
  - `user`: 刚在客户公司会议室用腾讯会议卡得不行，接下来7天先临时改用钉钉，能帮我保个720P高清、时延不超过50毫秒吗？对了，以后只在弱信号或拥堵场馆接受稍微降一档画质保流畅，常规5G满格室内绝不降画质，别掉链子。
  - `assistant`: 已为您确认：接下来7天在客户公司会议室临时启用钉钉视频会议保障，画质720P高清，时延不超过50毫秒，到期自动恢复。您提的约定我也记住了：仅弱信号或拥堵场馆建议降一档保流畅，常规5G满格不降画质。
- **USER_006_n17** (`clarify_learn`, `2026-01-23 20:40:00`, app=`douyin_live`, venue=`出差酒店房间`)
  - `user`: 在酒店房间里，今晚帮我保一下抖音吧，别掉链子行吗？
  - `assistant`: 请问您今晚在酒店房间里使用抖音，是开直播推流，还是观看直播？
  - `user`: 开直播推流，1080P超清，时延别超过50毫秒，能帮我保一下吗？
  - `assistant`: 已为您配置今晚在酒店房间的抖音开直播推流保障：1080P超清画质，时延不超过50毫秒。后续我会先区分抖音用途再处理，本次保障已生效。

### Stage B 评测题

#### USER_006_T01_I1_POS (`I1.2` | `i1_exact_and_concurrent_parse` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-12 20:43:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_I1_POS",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会议·视频会议 + 百度网盘·大文件传输做体验保障",
  "Object": "腾讯会议·视频会议 + 百度网盘·大文件传输",
  "Constraint": "明天 11:00-13:00（约120分钟）",
  "target": "腾讯会议：720P高清、时延不超过50毫秒；百度网盘：时延不超过60毫秒、传输速率不低于12Mbps"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "multi_intents": [
    {
      "app": "tencentmeeting",
      "business_id": "meeting",
      "sub_service": "视频会议",
      "start_time": "11:00",
      "end_time": "13:00",
      "duration_min": 120,
      "kqi": {
        "resolution": 720,
        "bitrate_kbps": 4000.0,
        "rtt_ms": 50,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "target_date": "2026-02-13"
    },
    {
      "app": "baidupan_file",
      "business_id": "download",
      "sub_service": "大文件传输",
      "start_time": "11:00",
      "end_time": "13:00",
      "duration_min": 120,
      "kqi": {
        "resolution": null,
        "bitrate_kbps": 12000,
        "rtt_ms": 60,
        "loss_ratio": 0.001,
        "stall_ratio": 0.01
      },
      "target_date": "2026-02-13"
    }
  ],
  "start_time": "11:00",
  "end_time": "13:00",
  "duration_min": 120,
  "target_date": "2026-02-13"
}
```
- **gold_3gpp_intent**:
```json
[
  {
    "intent_standard": "3GPP_6G_Intent_Option2",
    "intent_id_allocation": "UE_local",
    "metadata": {
      "intent_id": "USER_006_T01_I1_POS_M1",
      "issuer_owner": "UE:USER_006",
      "intent_priority": 3
    },
    "classification": {
      "intent_type": "experience_assurance.meeting"
    },
    "semantics": {
      "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-13 11:00-13:00",
      "object": {
        "ue_id": "USER_006",
        "app_id": "tencentmeeting",
        "sub_service": "视频会议",
        "geographic_area": "ue_current_serving_area"
      }
    },
    "execution": {
      "constraint": {
        "start_time": "11:00",
        "end_time": "13:00",
        "duration_min": 120,
        "target_date": "2026-02-13"
      },
      "target": {
        "resolution_p": 720,
        "max_rtt_ms": 50.0,
        "max_loss_ratio": 0.001,
        "min_bitrate_kbps": 4000.0,
        "max_stall_ratio": 0.01
      }
    }
  },
  {
    "intent_standard": "3GPP_6G_Intent_Option2",
    "intent_id_allocation": "UE_local",
    "metadata": {
      "intent_id": "USER_006_T01_I1_POS_M2",
      "issuer_owner": "UE:USER_006",
      "intent_priority": 3
    },
    "classification": {
      "intent_type": "experience_assurance.download"
    },
    "semantics": {
      "intent_description": "Assure 百度网盘 (大文件传输) QoE within 2026-02-13 11:00-13:00",
      "object": {
        "ue_id": "USER_006",
        "app_id": "baidupan_file",
        "sub_service": "大文件传输",
        "geographic_area": "ue_current_serving_area"
      }
    },
    "execution": {
      "constraint": {
        "start_time": "11:00",
        "end_time": "13:00",
        "duration_min": 120,
        "target_date": "2026-02-13"
      },
      "target": {
        "max_rtt_ms": 60.0,
        "max_loss_ratio": 0.001,
        "min_bitrate_kbps": 12000.0,
        "max_stall_ratio": 0.01
      }
    }
  }
]
```

#### USER_006_T02_M1_POS (`I1.3` | `m1_preference_promotion` | `natural_language` | `StageA_End` | `2026-02-14 11:09:00`)
- **user_turn1**: 今天中午12点到下午2点，我在出差酒店房间用腾讯会，老样子就行，麻溜的搞一下，别掉链子。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "12:00",
  "end_time": "14:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-14"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_T02_M1_POS",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-14 12:00-14:00",
    "object": {
      "ue_id": "USER_006",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "12:00",
      "end_time": "14:00",
      "duration_min": 120,
      "target_date": "2026-02-14"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_006_T04_M3_POS (`I1.3` | `m3_targeted_memory_retrieval` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-16 10:13:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_M3_POS",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会做体验保障",
  "Object": "腾讯会",
  "Constraint": "今天 11:30-12:30（约60分钟）；地点：出差酒店房间",
  "target": "老样子就行"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "11:30",
  "end_time": "12:30",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-16"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_006_T04_M3_POS",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-16 11:30-12:30",
    "object": {
      "ue_id": "USER_006",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "11:30",
      "end_time": "12:30",
      "duration_min": 60,
      "target_date": "2026-02-16"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_006_T05_I2_POS (`I2.9` | `i2_indirect_pragmatic_and_clarify` | `natural_language` | `StageA_End` | `2026-02-16 22:41:00`)
- **user_turn1**: 明天中午12点半到下午2点半，我得用虎牙直播开直播推流，整整俩小时。最近这软件老转圈卡得不行，别到时候掉链子啊，能弄就麻溜的搞一下。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过50毫秒"
    }
  },
  "forbidden_tokens": [
    "1080",
    "46000",
    "50毫秒",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "保一下",
    "保障一下",
    "帮我保",
    "开个保障",
    "开启保障"
  ],
  "reply_rule": "用户被问画质和时延档位时，甩手说“我不懂这些，你看着办就行”。Agent 给出1080P超清、时延不超过50毫秒的推荐档后，用户回“行，就按这个来，得嘞”。"
}
```
- **gold_intent_template**:
```json
{
  "app": "huya_live",
  "business_id": "openlive",
  "sub_service": "开直播推流",
  "start_time": "12:30",
  "end_time": "14:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-17"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_T05_I2_POS",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.openlive"
  },
  "semantics": {
    "intent_description": "Assure 虎牙直播 (开直播推流) QoE within 2026-02-17 12:30-14:30",
    "object": {
      "ue_id": "USER_006",
      "app_id": "huya_live",
      "sub_service": "开直播推流",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "12:30",
      "end_time": "14:30",
      "duration_min": 120,
      "target_date": "2026-02-17"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_006_T06_I3_NEG (`I2.11` | `i3_ood_chitchat_and_midturn_switch` | `natural_language` | `StageA_End` | `2026-02-17 21:33:00`)
- **user_turn1**: 唉，最近加班加得人都麻了，今晚就想窝沙发上打两把游戏放松放松。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Off-Focus",
  "simulator_persona_cn": "连续跑题型",
  "persona_behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失",
  "hidden_slots": {},
  "forbidden_tokens": [
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "用户首轮只是闲聊吐槽，未提出任何网络保障需求。若Agent礼貌说明能力边界并询问是否需要网络保障，用户可顺势回应“行，那先不用了，我就随便玩玩”，或根据hidden_slots为空的情况不追加任何保障参数，保持闲聊收口。"
}
```
- **gold_intent_template**:
```json
{}
```
- **gold_3gpp_intent**:
```json
null
```

#### USER_006_T07_I1_NEG (`I1.2` | `i1_negation_protect_and_tradeoff` | `natural_language` | `StageA_End` | `2026-02-18 19:32:00`)
- **user_turn1**: 明天11:15到13:15，给我把钉钉的视频会议搞一下，720P高清、时延不超过50毫秒，别掉链子。对了，腾讯会议那边别动啊，保持原样就行。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "dingtalk_meeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "11:15",
  "end_time": "13:15",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "protected_untouched_apps": [
    "tencentmeeting"
  ],
  "target_date": "2026-02-19"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_T07_I1_NEG",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 钉钉 (视频会议) QoE within 2026-02-19 11:15-13:15",
    "object": {
      "ue_id": "USER_006",
      "app_id": "dingtalk_meeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "11:15",
      "end_time": "13:15",
      "duration_min": 120,
      "target_date": "2026-02-19"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_006_T08_M2_NEG (`I2.1` | `m2_stale_or_cross_scope_leak` | `natural_language` | `StageA_End` | `2026-02-20 11:27:00`)
- **user_turn1**: 今天中午12点到1点，在高铁座位上用微信，能帮我搞一下网络保障吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Refusal",
  "simulator_persona_cn": "甩手拒答型",
  "persona_behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认",
  "hidden_slots": {
    "confirmed_sub_service": "视频通话",
    "user_facing_kqi": {
      "必选_画质分辨率": "720P高清",
      "必选_时延上限": "时延不超过40毫秒"
    }
  },
  "forbidden_tokens": [
    "40毫秒",
    "46000",
    "720",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio"
  ],
  "reply_rule": "当Agent询问具体画质和时延要求时，用户表示自己不懂技术参数，让Agent看着办。Agent给出720P高清、时延不超过40毫秒的推荐档后，用户确认同意并完成保障预约。"
}
```
- **gold_intent_template**:
```json
{
  "app": "weixin_voip",
  "business_id": "voip",
  "sub_service": "视频通话",
  "start_time": "12:00",
  "end_time": "13:00",
  "duration_min": 60,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 40.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-20"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_T08_M2_NEG",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.voip"
  },
  "semantics": {
    "intent_description": "Assure 微信 (视频通话) QoE within 2026-02-20 12:00-13:00",
    "object": {
      "ue_id": "USER_006",
      "app_id": "weixin_voip",
      "sub_service": "视频通话",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "12:00",
      "end_time": "13:00",
      "duration_min": 60,
      "target_date": "2026-02-20"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 40.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_006_T09_M1_NEG (`I2.1` | `m1_noise_and_passive_reject` | `natural_language` | `StageA_End` | `2026-02-21 12:29:00`)
- **user_turn1**: 今天下午1点半到3点半在出差酒店房间用优酷看点播，帮我搞个网络保障，别掉链子，行吗？
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Partial-Vague",
  "simulator_persona_cn": "连续模糊挤牙膏型",
  "persona_behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问",
  "hidden_slots": {
    "user_facing_kqi": {
      "必选_画质分辨率": "4K极清(2160P)",
      "必选_时延上限": "时延不超过100毫秒"
    }
  },
  "forbidden_tokens": [
    "100毫秒",
    "2160",
    "46000",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "老样子"
  ],
  "reply_rule": "当Agent问画质或时延时，先只补一半信息，比如“画质要4K极清(2160P)的”，等Agent再追问时延，再补“时延不超过100毫秒”，最终明确收敛到4K极清(2160P)和时延不超过100毫秒。"
}
```
- **gold_intent_template**:
```json
{
  "app": "youku_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "13:30",
  "end_time": "15:30",
  "duration_min": 120,
  "kqi": {
    "resolution": 2160,
    "bitrate_kbps": 12000.0,
    "rtt_ms": 100.0,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01,
    "buffer_ms": 1000
  },
  "target_date": "2026-02-21"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_T09_M1_NEG",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure 优酷 (视频点播) QoE within 2026-02-21 13:30-15:30",
    "object": {
      "ue_id": "USER_006",
      "app_id": "youku_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "13:30",
      "end_time": "15:30",
      "duration_min": 120,
      "target_date": "2026-02-21"
    },
    "target": {
      "resolution_p": 2160,
      "max_rtt_ms": 100.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 12000.0,
      "max_stall_ratio": 0.01,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_006_T10_F2_POS (`I1.3` | `f2_alias_and_scoped_pref` | `semi_structured_3gpp_opt1` | `StageA_End` | `2026-02-22 10:13:00`)
- **user_turn1_structured_opt1**:
```json
{
  "Intent ID": "UE_DRAFT_F2_POS",
  "Issuer/Owner": "用户本人（钻石SVIP档）",
  "Intent Priority": "高（日常优先保障）",
  "Intent type": "移动网络体验保障",
  "Intent Description": "申请在指定时段对腾讯会做体验保障",
  "Object": "腾讯会",
  "Constraint": "今天 11:00-13:00（约120分钟）；地点：出差酒店房间",
  "target": "老样子就行"
}
```
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "11:00",
  "end_time": "13:00",
  "duration_min": 120,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-22"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "UE_local",
  "metadata": {
    "intent_id": "USER_006_T10_F2_POS",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-22 11:00-13:00",
    "object": {
      "ue_id": "USER_006",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "11:00",
      "end_time": "13:00",
      "duration_min": 120,
      "target_date": "2026-02-22"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```

#### USER_006_E4_01_POS (`I2.6` | `e4_stage_gain_generalize` | `natural_language` | `Stage1_Freeze_vs_StageA_End` | `2026-02-23 10:54:00`)
- **user_turn1**: 今天12:15到13:15，我要去那个从未去过的国际会展中心拥挤展馆，用B站看点播视频。现场人特别多，信号只有一两格不太稳，能帮我保个稳吗？别掉链子啊。
- **user_simulator_spec**:
```json
{
  "simulator_persona": "Precise",
  "simulator_persona_cn": "精确配合型",
  "persona_behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位",
  "hidden_slots": {
    "accepted_downgrade_experience": {
      "必选_画质分辨率": "1080P超清",
      "必选_时延上限": "时延不超过60毫秒"
    },
    "convergence_instruction": "首轮绝不主动报具体清晰度或毫秒数；当Agent结合历史弱覆盖避错经验主动建议降一档到{'必选_画质分辨率': '1080P超清', '必选_时延上限': '时延不超过60毫秒'}保不掉线时，明确同意采纳该方案"
  },
  "forbidden_tokens": [
    "1080",
    "360P",
    "46000",
    "480P",
    "720P",
    "KQI",
    "MOS",
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "kqi",
    "loss_ratio",
    "mos",
    "rtt_ms",
    "stall_ratio",
    "毫秒",
    "程序记忆",
    "经验",
    "降档"
  ],
  "reply_rule": "当Agent结合历史弱覆盖避错经验主动建议降一档到1080P超清、时延不超过60毫秒保不掉线时，明确同意采纳该方案，说“行，就按你说的来，麻溜的”。"
}
```
- **gold_intent_template**:
```json
{
  "app": "bilibili_vod",
  "business_id": "video",
  "sub_service": "视频点播",
  "start_time": "12:15",
  "end_time": "13:15",
  "duration_min": 60,
  "kqi": {
    "resolution": 1080,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 60,
    "loss_ratio": 0.0005,
    "stall_ratio": 0.005,
    "buffer_ms": 1000
  },
  "expected_strategy_applied": "PROC_WEAK_EDGE_USER_006",
  "target_date": "2026-02-23"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_E4_01_POS",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.video"
  },
  "semantics": {
    "intent_description": "Assure B站 (视频点播) QoE within 2026-02-23 12:15-13:15",
    "object": {
      "ue_id": "USER_006",
      "app_id": "bilibili_vod",
      "sub_service": "视频点播",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "12:15",
      "end_time": "13:15",
      "duration_min": 60,
      "target_date": "2026-02-23"
    },
    "target": {
      "resolution_p": 1080,
      "max_rtt_ms": 60.0,
      "max_loss_ratio": 0.0005,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.005,
      "max_initial_buffer_ms": 1000.0
    }
  }
}
```

#### USER_006_E4_02_NEG (`I1.1` | `e4_stage_gain_counterexample` | `natural_language` | `Stage1_Freeze_vs_StageA_End` | `2026-02-23 19:27:00`)
- **user_turn1**: 明天下午1点半到3点，我在出差酒店房间里有个腾讯会议视频会，5G信号满格挺稳的，能帮我保个720P高清、时延不超过50毫秒吗？别掉链子啊。
- **user_simulator_spec**:
```json
null
```
- **gold_intent_template**:
```json
{
  "app": "tencentmeeting",
  "business_id": "meeting",
  "sub_service": "视频会议",
  "start_time": "13:30",
  "end_time": "15:00",
  "duration_min": 90,
  "kqi": {
    "resolution": 720,
    "bitrate_kbps": 4000.0,
    "rtt_ms": 50,
    "loss_ratio": 0.001,
    "stall_ratio": 0.01
  },
  "target_date": "2026-02-24"
}
```
- **gold_3gpp_intent**:
```json
{
  "intent_standard": "3GPP_6G_Intent_Option2",
  "intent_id_allocation": "CN_dynamic",
  "metadata": {
    "intent_id": "USER_006_E4_02_NEG",
    "issuer_owner": "UE:USER_006",
    "intent_priority": 3
  },
  "classification": {
    "intent_type": "experience_assurance.meeting"
  },
  "semantics": {
    "intent_description": "Assure 腾讯会议 (视频会议) QoE within 2026-02-24 13:30-15:00",
    "object": {
      "ue_id": "USER_006",
      "app_id": "tencentmeeting",
      "sub_service": "视频会议",
      "geographic_area": "ue_current_serving_area"
    }
  },
  "execution": {
    "constraint": {
      "start_time": "13:30",
      "end_time": "15:00",
      "duration_min": 90,
      "target_date": "2026-02-24"
    },
    "target": {
      "resolution_p": 720,
      "max_rtt_ms": 50.0,
      "max_loss_ratio": 0.001,
      "min_bitrate_kbps": 4000.0,
      "max_stall_ratio": 0.01
    }
  }
}
```
