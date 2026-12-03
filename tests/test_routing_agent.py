from dataclasses import replace

import pytest

from agent.llm import ModelTurn
from agent.loop import ChatTurn, run_turn
from agent.tools import build_tools
from agent.workspace import RunSearch, validate_ops
from tests.test_agent import _ScriptModel, _context


def test_routing_mode_withdraws_site_tools_and_rejects_site_proposals():
    context = _context()
    snapshot = context.snapshot.model_copy(update={"problem_type": "routing"})
    tools = build_tools(replace(context, snapshot=snapshot))
    assert {tool.name for tool in tools} == {"get_workspace", "list_scenes", "list_experiments", "get_experiment", "list_plugins"}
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


def test_pilot_tensor_explanation_and_execution_limits_are_in_the_local_prompt():
    from agent.prompts import UNSUPPORTED
    from config.project_config import load_default_config
    routing = load_default_config().routing
    text = "\n".join(UNSUPPORTED)
    assert "PILOT" in text and "张量演化与评价要求同时为 tensor" in text
    assert "初始化与全局新种子规划仍在 CPU" in text
    assert "助手目前不支持启动选线或设置接入点" in text
    assert f"默认种群 {routing.popsize}、默认迭代 {routing.max_generations} 代" in text
    assert "搜索跑满迭代次数后停止" in text and "初始化不计入代数" in text
    assert "在最大档距内无法落塔" in text and "任务正常完成并保存空线路" in text
    assert "保留各目标的最优代表" in text
    assert "第四个目标为最不利中间塔的退距缺口" in text and "所有塔达标即为零" in text
    assert "运行状态随现有轮询显示从任务提交起计算的已用时" in text
