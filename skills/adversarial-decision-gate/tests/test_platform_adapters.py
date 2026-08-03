import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
REFERENCE = SKILL_ROOT / "references" / "subagent-prompts.md"


class PlatformAdapterContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = REFERENCE.read_text(encoding="utf-8")

    def test_core_protocol_is_platform_neutral(self):
        self.assertIn("## 平台无关编排契约", self.text)
        self.assertIn("事实轴与价值轴必须使用隔离上下文", self.text)
        self.assertIn("主 agent 必须亲自复核", self.text)

    def test_codex_adapter_names_real_collaboration_tools(self):
        self.assertIn("## Codex 编排适配", self.text)
        for tool_name in (
            "spawn_agent",
            "wait_agent",
            "send_message",
            "followup_task",
        ):
            self.assertIn(f"`{tool_name}`", self.text)

    def test_kimi_adapter_remains_available_without_being_the_default(self):
        self.assertIn("## Kimi Code 编排适配", self.text)
        self.assertIn("`Agent`", self.text)
        self.assertNotIn("## kimi-code 编排要点", self.text)

    def test_adapter_selection_requires_capability_detection(self):
        self.assertIn("先按当前宿主实际暴露的工具选择适配层", self.text)
        self.assertIn("不得因为文档示例来自某个平台而假定工具存在", self.text)


if __name__ == "__main__":
    unittest.main()
