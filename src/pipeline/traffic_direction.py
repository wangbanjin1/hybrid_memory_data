"""Resolve an assurance policy without turning a default into user evidence."""
DEFAULTS = {
    'balanced': '双向均衡',
    'uplink_dominant': '上行优先',
    'downlink_dominant': '下行优先',
    'uplink_or_downlink': '下行优先',
}
PRIORITY = {'上行': '上行优先', '下行': '下行优先', '双向': '双向均衡'}


def direction_policy(traffic_dir, requested, transfer=None):
    default = DEFAULTS[traffic_dir]
    if traffic_dir == 'uplink_or_downlink' and transfer:
        default = {'上传': '上行优先', '下载': '下行优先', '双向': '双向均衡'}[transfer]
    effective = default if requested == '未指定' else PRIORITY[requested]
    return dict(user_direction=requested, default_policy=default,
                effective_policy=effective, considered_directions=['上行', '下行'])
