"""Independent business fixtures. Row numbers are pinned to the baseline task order.
Only metadata, no user messages, dates or simulated events.
"""
def fixtures():
    base=dict(目标应用="tencentmeeting",子业务类型="会议",交互模式="I1.1",P2="P2_002",P3="P3_002",业务数量="单业务")
    cases={}
    def put(i,negative,mode="I1.1",p3=2,p2=2,**more):
        f=base|dict(交互模式=mode,P3=f"P3_{p3:03d}",P2=f"P2_{p2:03d}")|more
        cases[i]=(f,negative)
    active=dict(事件执行状态="已结束",事件证据来源="对话与单据",跨源事件关联="同一场次")
    repeat=active|dict(有效重复次数=5,重复关系="同配置",配置选择方式="用户自主选择",初始偏好="无")
    ttl=dict(事件证据来源="仅对话",偏好变化方式="明确修改",初始偏好="已有默认偏好",变更期限="限期")
    live=dict(目标应用="douyin_live",子业务类型="开直播")
    put(0,dict(有效重复次数=4),**repeat)
    put(1,dict(多源证据关系="相互冲突"),**active,多源证据关系="相互印证")
    put(2,dict(事件执行状态="已结束"),事件执行状态="仅咨询",事件证据来源="仅对话")
    put(3,dict(历史异常="无"),**active,历史异常="短单")
    put(4,dict(变更期限="长期"),**ttl)
    put(5,dict(偏好变化方式="保持",变更期限=None),**ttl)
    put(6,dict(有效重复次数=1),**repeat,**live,偏好变化方式="逐步迁移")
    put(7,dict(有效重复次数=5),**(repeat|dict(有效重复次数=1)))
    put(8,dict(变更影响范围="全部适用场景"),**ttl,变更影响范围="单一场景",偏好适用范围="地点")
    put(9,dict(参照方式="同日"),"I1.3",12,**active,参照方式="运行质量",目标时段覆盖="跨时段")
    put(10,dict(时间调整方式=None),"I1.3",6,**active,参照方式="相对时间",时间调整方式="推迟")
    put(11,dict(目标应用="huya_live"),"I1.3",11,**active,**live,参照方式="用途")
    put(12,dict(场所识别线索="仅基站"),"I1.3",11,**active,场所识别线索="两者都有",参照方式="场所")
    put(13,dict(交互模式="I1.3"),"I2.2",11,**active,参照方式="同日",目标时段覆盖="跨时段")
    put(14,dict(干扰事件类型="无",干扰事件数量=0),"I2.10",11,干扰事件类型="已撤销任务",干扰事件数量=1)
    put(15,dict(简称对应对象数=2),"I1.3",5,事件证据来源="仅对话",简称对应对象数=1,P5="P5_009")
    put(16,dict(偏好适用范围="全局"),"I1.3",27,偏好适用范围="地点",事件证据来源="仅对话")
    period=repeat|dict(周期粒度="日",周期适用日期="仅工作日")
    put(17,dict(有效重复次数=3),"I1.3",26,**period)
    put(18,dict(历史范围="已有"),"I2.1",27,历史范围="空白",初始偏好="无",初始个人约定="无")
    put(19,dict(变更对比="相同"),**repeat,变更对比="不同")
    for i,t in enumerate(["多个并发任务","多个独立任务"]):
        put(20+i,dict(并列提出需求=None),"I1.2",3,37,业务数量="多业务",并列提出需求=t)
    put(22,dict(P5="P5_000"),P5="P5_003")
    put(23,dict(P2="P2_006"))
    put(24,dict(P2="P2_002"),p2=1)
    put(25,dict(参数数量="单指标"),参数数量="多指标",参数约束形式="下限")
    put(26,dict(P2="P2_002"),"I2.9",24,8)
    put(27,dict(P3="P3_002"),"I2.1",27)
    put(28,dict(P3="P3_002"),"I2.9",19)
    put(29,dict(P2="P2_002"),"I1.5",2,6)
    put(30,dict(参数合法性="合法"),"I1.5",2,7,参数合法性="套餐超限")
    put(31,dict(参数合法性="合法"),"I2.6",2,23,参数合法性="套餐超限")
    put(32,dict(修改需求=None),"I3.5",9,修改需求="修改参数")
    put(33,dict(反问=None),"I3.4",27,反问="追问规则")
    put(34,dict(P2="P2_025"),"I1.4",4,33)
    put(35,dict(P2="P2_027"),"I2.11",4,25)
    pairs=[
      (live|dict(场馆="大型",开始要求="按惯例"),live|dict(场馆="大型",开始要求="整点"),"开始要求"),
      (dict(目标应用="weixin_voip",子业务类型="视频通话",直播角色="对词"),live|dict(直播角色="开播"),"直播角色"),
      (dict(节假日="是",会议用途="例会"),dict(节假日="是",会议用途="值班"),"会议用途"),
      (dict(会议用途="路演"),dict(会议用途="短会"),"会议用途"),
      (live|dict(直播角色="上麦"),dict(目标应用="douyin_live",子业务类型="看直播",直播角色="观看"),"直播角色"),
      (live|dict(场馆="高密",画质要求="可协商"),live|dict(场馆="高密",画质要求="坚持原画"),"画质要求")]
    for j,(yes,no,key) in enumerate(pairs):
        for z in (0,2):
            put(36+j*4+z,{key:no[key]},"I1.3",5,事件证据来源="仅对话",**yes)
            put(37+j*4+z,{key:yes[key]},事件证据来源="仅对话",**no)
    put(60,dict(事件执行状态="仅咨询"),**active)
    put(61,dict(简称对应对象数=0),事件证据来源="仅对话",简称对应对象数=1)
    put(62,dict(周期粒度="无固定周期",周期适用日期=None),**period)
    put(63,dict(处理经验类型="异常避错"),"I1.3",5,处理经验类型="资源查询")
    put(64,dict(处理经验变更="保持"),"I1.3",5,处理经验变更="纠正",事件证据来源="仅对话")
    return cases
