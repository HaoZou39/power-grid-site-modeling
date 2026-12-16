from dataclasses import replace

import pytest

from agent.llm import ModelTurn, ToolCall
from agent.loop import ChatTurn, run_turn
from agent.tools import build_tools
from agent.workspace import RoutingSearchState, RunRouting, RunSearch, validate_ops
from tests.test_agent import _ScriptModel, _context


def test_routing_mode_withdraws_site_tools_and_rejects_site_proposals():
    context = _context()
    snapshot = context.snapshot.model_copy(update={"problem_type": "routing"})
    tools = build_tools(replace(context, snapshot=snapshot))
    assert {tool.name for tool in tools} == {"get_workspace", "list_scenes", "list_experiments", "get_experiment", "list_plugins", "list_adjustments", "propose_changes"}
    with pytest.raises(ValueError, match="选线模式"):
        validate_ops(snapshot, [RunSearch(kind="run_search", plugin_id="site.guided_search")])


def test_routing_agent_dry_evaluation_has_no_site_ranking_or_editing():
    context = _context()
    snapshot = context.snapshot.model_copy(update={"problem_type": "routing", "poses": [], "regions": [], "selected_pose_id": None})
    model = _ScriptModel([ModelTurn("请在选线面板指定两端；当前净空未校核。", [])])
    reply = run_turn(model, build_tools(replace(context, snapshot=snapshot)),
        [ChatTurn("user", "帮我启动选线")], snapshot, 2)
    assert reply.proposal is None and reply.recommended == []
    prompt = model.seen[0][0]["content"]
    assert "当前是选线模式" in prompt and "净空未校核" in prompt
    assert not any(item["function"]["name"] == "recommend_poses" for item in model.tools_seen[0])


START = {"lng": 120.450001, "lat": 27.523001}
END = {"lng": 120.460002, "lat": 27.532002}


def _routing_context(**changes):
    context = _context()
    state = RoutingSearchState.model_validate({"start": START, "end": END, "endpoints_locked": False, "voltage_kv": 110, "icing_return_period_years": 30, **changes})
    return replace(context, snapshot=context.snapshot.model_copy(update={"problem_type": "routing", "routing_search": state}))


def test_routing_proposes_current_endpoints_or_points_explicitly_supplied_over_two_turns():
    for context, messages, points in [
        (_routing_context(endpoints_locked=True), [ChatTurn("user", "按地图选线")], {}),
        (_routing_context(start=None, end=None), [
            ChatTurn("user", "从 120.450001，27.523001 开始布线"), ChatTurn("assistant", "请给终点。"),
            ChatTurn("user", "终点为经度 120.460002、纬度 27.532002"),
        ], {"start": START, "end": END}),
    ]:
        args = {"rationale": "按两端接入点选线", "ops": [{"kind": "run_routing", **points}]}
        model = _ScriptModel([ModelTurn("", [ToolCall("1", "propose_changes", args)])])
        reply = run_turn(model, build_tools(context), messages, context.snapshot, 2)
        assert reply.proposal.ops[0].model_dump(exclude_none=True) == args["ops"][0]
        assert reply.proposal.memory == [] and reply.tool_trace[0].ok


def test_inspection_attachment_or_model_response_cannot_supply_missing_user_coordinates():
    context = _routing_context(start=None)
    args = {"rationale": "使用起点", "ops": [{"kind": "run_routing", "start": START}]}
    model = _ScriptModel([ModelTurn("", [ToolCall("1", "propose_changes", args)]),
                          ModelTurn("请提供起点经纬度。", [])])
    reply = run_turn(model, build_tools(context),
                     [ChatTurn("assistant", "120.450001，27.523001"),
                      ChatTurn("user", "运行选线\n【界面提供的当前选线信息，仅供本次对话参考】120.450001，27.523001")],
                     context.snapshot, 2)
    assert reply.proposal is None and not reply.tool_trace[0].ok


@pytest.mark.parametrize(("state", "ops", "error"), [
    ({"end": None}, [{}], "缺少"),
    ({"end": START}, [{}], "重合"),
    ({"endpoints_locked": True}, [{"start": END}], "绑定"),
    ({"blocked_reason": "当前场景只读"}, [{}], "只读"),
    ({}, [{}, {}], "单独"),
])
def test_invalid_launch_is_rejected(state, ops, error):
    with pytest.raises(ValueError, match=error):
        validate_ops(_routing_context(**state).snapshot, [RunRouting(kind="run_routing", **op) for op in ops])


def test_tool_schemas_and_validation_keep_the_problem_types_separate():
    import json
    route_tool = {tool.name: tool for tool in build_tools(_routing_context())}["propose_changes"]
    site_tool = {tool.name: tool for tool in build_tools(_context())}["propose_changes"]
    assert "run_search" not in json.dumps(route_tool.params_schema)
    assert "run_routing" not in json.dumps(site_tool.params_schema)
    for data in [
        {"ops": [{"kind": "run_search", "plugin_id": "site.guided_search"}]},
        {"ops": [{"kind": "run_routing", "start": {"lng": 181, "lat": 27}}]},
        {"ops": [{"kind": "run_routing", "algorithm": {"max_generations": 1}}]},
        {"ops": [{"kind": "run_routing"}], "memory": [{}]},
    ]:
        with pytest.raises(ValueError):
            route_tool.handler({"rationale": "测试", **data})
    with pytest.raises(ValueError, match="切换到选线"):
        validate_ops(_context().snapshot, [RunRouting(kind="run_routing")])


def test_pilot_tensor_explanation_and_execution_limits_are_in_the_local_prompt():
    from agent.prompts import UNSUPPORTED
    from config.project_config import load_default_config
    routing = load_default_config().routing
    text = "\n".join(UNSUPPORTED)
    assert "PILOT" in text and "张量演化与评价要求同时为 tensor" in text
    assert "初始化与全局新种子规划仍在 CPU" in text
    assert "确认后使用与「开始选线」一致的设置" in text
    assert f"默认种群 {routing.popsize}、默认迭代 {routing.max_generations} 代" in text
    assert "搜索跑满迭代次数后停止" in text and "初始化不计入代数" in text
    assert "在最大档距内无法落塔" in text and "任务正常完成并保存空线路" in text
    assert "保留各目标的最优代表" in text
    assert "第四个目标为最不利中间塔的退距缺口" in text and "所有塔达标即为零" in text
    assert "运行状态随现有轮询显示从任务提交起计算的已用时" in text


@pytest.mark.parametrize("message, suggested, accepted", [
    ("按 220 kV 布线", 220, True),
    ("按 220 kV 布线", 110, False),
    ("按地图端点布线", 220, False),
    ("选线时要避开已有 220 kV 线路", 220, False),
    ("开始选线\n【界面提供的当前选线信息】220 kV", 220, False),
])
def test_voltage_override_requires_the_users_planning_voltage(message, suggested, accepted):
    context = _routing_context()
    args = {"rationale": "按规划电压选线", "ops": [{"kind": "run_routing", "voltage_kv": suggested}]}
    model = _ScriptModel([ModelTurn("", [ToolCall("voltage", "propose_changes", args)]),
                          ModelTurn("请确认本次规划线路的电压。", [])])
    reply = run_turn(model, build_tools(context), [ChatTurn("user", message)], context.snapshot, 2)
    assert (reply.proposal is not None) == accepted


def test_panel_requires_period_and_a_voltage_for_new_proposal():
    for changes, message in [({"icing_return_period_years": None}, "重现期"), ({"voltage_kv": None}, "电压")]:
        with pytest.raises(ValueError, match=message):
            validate_ops(_routing_context(**changes).snapshot, [RunRouting(kind="run_routing")])


def test_voltage_survives_an_explicitly_requested_endpoint_reply():
    context = _routing_context(voltage_kv=None, start=None)
    args = {"rationale": "使用指定的规划电压和起点", "ops": [{"kind": "run_routing", "voltage_kv": 220, "start": START}]}
    model = _ScriptModel([ModelTurn("", [ToolCall("route", "propose_changes", args)])])
    messages = [ChatTurn("user", "按 220 kV 选线"), ChatTurn("assistant", "请提供起点坐标。"),
                ChatTurn("user", "起点为 120.450001，27.523001")]
    reply = run_turn(model, build_tools(context), messages, context.snapshot, 2)
    assert reply.proposal.ops[0].voltage_kv == 220
