(function() {
  var style = getComputedStyle(document.documentElement);
  var accent = style.getPropertyValue('--accent').trim();
  var accent2 = style.getPropertyValue('--accent2').trim();
  var ink = style.getPropertyValue('--ink').trim();
  var muted = style.getPropertyValue('--muted').trim();
  var rule = style.getPropertyValue('--rule').trim();
  var bg2 = style.getPropertyValue('--bg2').trim();
  var ragColor = '#6366f1';
  var agentColor = '#ec4899';
  var crossColor = '#f59e0b';

  // ============ Chart 1: Heatmap 场景 × 方案适配度 ============
  var hm = echarts.init(document.getElementById('chart-heatmap'), null, { renderer: 'svg' });
  var xLabels = ['知识问答', '产品选型', 'AI 报价', '安装评估', '订单查询', '工单流转', '人工转接', '产品选型增强', '故障树诊断'];
  var yLabels = ['RAG 纯检索', 'RAG + 交叉', 'Agent 骨架', 'Agent 完整', 'Agent 增强'];

  // value: 0=不适用, 1=弱, 2=中, 3=强, 4=非常强
  var data = [
    // [x_index, y_index, value]
    // 知识问答: RAG纯=4, RAG交叉=3, Agent骨架=2, Agent完整=1, Agent增强=1
    [0, 0, 4], [0, 1, 3], [0, 2, 2], [0, 3, 1], [0, 4, 1],
    // 产品选型
    [1, 0, 4], [1, 1, 4], [1, 2, 2], [1, 3, 1], [1, 4, 1],
    // AI报价
    [2, 0, 0], [2, 1, 1], [2, 2, 3], [2, 3, 4], [2, 4, 4],
    // 安装评估
    [3, 0, 0], [3, 1, 1], [3, 2, 3], [3, 3, 4], [3, 4, 4],
    // 订单查询
    [4, 0, 0], [4, 1, 0], [4, 2, 3], [4, 3, 4], [4, 4, 4],
    // 工单流转
    [5, 0, 0], [5, 1, 0], [5, 2, 1], [5, 3, 3], [5, 4, 4],
    // 人工转接
    [6, 0, 0], [6, 1, 0], [6, 2, 2], [6, 3, 3], [6, 4, 4],
    // 产品选型增强（交叉）
    [7, 0, 2], [7, 1, 4], [7, 2, 2], [7, 3, 2], [7, 4, 3],
    // 故障树诊断（交叉）
    [8, 0, 1], [8, 1, 3], [8, 2, 2], [8, 3, 3], [8, 4, 4],
  ];

  // 用字符串 label 替代数值显示
  var labelMap = { 0: '不适用', 1: '弱', 2: '中', 3: '强', 4: '非常强' };

  hm.setOption({
    animation: false,
    tooltip: {
      appendToBody: true,
      formatter: function(p) {
        return xLabels[p.value[0]] + ' × ' + yLabels[p.value[1]] + '<br/>适配度: <b>' + labelMap[p.value[2]] + '</b>';
      }
    },
    grid: { top: 50, left: 120, right: 40, bottom: 80 },
    xAxis: {
      type: 'category',
      data: xLabels,
      axisLabel: { color: muted, rotate: 35, fontSize: 11 },
      axisLine: { lineStyle: { color: rule } },
      splitArea: { show: false }
    },
    yAxis: {
      type: 'category',
      data: yLabels,
      axisLabel: { color: muted, fontSize: 12, fontWeight: 600 },
      axisLine: { lineStyle: { color: rule } },
      splitArea: { show: false }
    },
    visualMap: {
      min: 0, max: 4, calculable: false, orient: 'horizontal',
      left: 'center', bottom: 20, itemWidth: 20, itemHeight: 12,
      text: ['非常强', '不适用'],
      textStyle: { color: muted, fontSize: 11 },
      inRange: {
        color: ['#f1f5f9', '#c7d2fe', '#818cf8', '#6366f1', '#4338ca']
      },
      outOfRange: { color: '#f8fafc' }
    },
    series: [{
      type: 'heatmap',
      data: data,
      label: {
        show: true,
        formatter: function(p) { return labelMap[p.value[2]]; },
        color: '#1e1b4b',
        fontSize: 11,
        fontWeight: 600
      },
      itemStyle: { borderColor: '#fff', borderWidth: 2, borderRadius: 3 }
    }]
  });

  // ============ Chart 2: Gauge 能力完成度 ============
  var gauge = echarts.init(document.getElementById('chart-gauge'), null, { renderer: 'svg' });

  gauge.setOption({
    animation: false,
    tooltip: { appendToBody: true },
    legend: {
      data: ['P0 已实现', 'P0 骨架待完善', 'P1 需完善', 'P2 可选'],
      bottom: 10,
      textStyle: { color: muted, fontSize: 12 },
      itemWidth: 14, itemHeight: 14
    },
    radar: {
      center: ['50%', '48%'],
      radius: '58%',
      indicator: [
        { name: '知识问答 RAG', max: 100 },
        { name: '产品选型', max: 100 },
        { name: 'AI 报价', max: 100 },
        { name: '安装评估', max: 100 },
        { name: '订单查询', max: 100 },
        { name: '工单流转', max: 100 },
        { name: '人工转接', max: 100 },
        { name: '交叉场景', max: 100 }
      ],
      shape: 'polygon',
      splitNumber: 4,
      axisName: {
        color: ink, fontSize: 12, fontWeight: 600
      },
      splitLine: { lineStyle: { color: rule, type: 'dashed' } },
      splitArea: { areaStyle: { color: ['#fafbff', '#ffffff', '#fafbff', '#ffffff'] } },
      axisLine: { lineStyle: { color: rule } }
    },
    series: [{
      type: 'radar',
      data: [
        {
          name: '当前完成度',
          value: [85, 70, 45, 45, 40, 15, 10, 10],
          areaStyle: {
            color: {
              type: 'linear', x: 0, y: 0, x2: 1, y2: 1,
              colorStops: [
                { offset: 0, color: 'rgba(37, 99, 235, 0.45)' },
                { offset: 1, color: 'rgba(236, 72, 153, 0.35)' }
              ]
            }
          },
          lineStyle: { color: accent, width: 2 },
          itemStyle: { color: accent },
          symbol: 'circle',
          symbolSize: 8,
          label: { show: true, position: 'top', color: ink, fontSize: 11, fontWeight: 700 }
        },
        {
          name: '目标完成度',
          value: [95, 90, 85, 85, 90, 80, 75, 70],
          areaStyle: { color: 'rgba(6, 182, 212, 0.2)' },
          lineStyle: { color: accent2, width: 2, type: 'dashed' },
          itemStyle: { color: accent2 },
          symbol: 'diamond',
          symbolSize: 8
        }
      ]
    }]
  });

  // 响应式
  window.addEventListener('resize', function() {
    hm.resize();
    gauge.resize();
  });
})();
