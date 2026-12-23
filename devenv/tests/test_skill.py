import json
import re
import shlex
import unittest

from pdv import cli, selfcopy, skill

from .fake import FakeRunner, Sandbox


def pdv_lines(markdown: str) -> list[str]:
    """Every pdv command the skill writes: the lines of its code blocks, and its inline code."""
    found = []
    for block in re.findall(r"```sh\n(.*?)```", markdown, re.S):
        found += [line.split("#", 1)[0].strip() for line in block.splitlines()]
    found += re.findall(r"`(pdv [^`]*)`", markdown)
    return [line for line in found if line.startswith("pdv ")]


class SkillTest(unittest.TestCase):
    def test_the_skill_names_only_commands_and_flags_pdv_has(self):
        lines = pdv_lines(skill.text())
        self.assertGreater(len(lines), 15)
        self.check_lines(lines)

    def test_the_pr_tests_skill_names_only_commands_and_flags_pdv_has(self):
        text = skill.text(skill=skill.PR_TESTS)
        self.assertTrue(text.startswith("---\nname: pr-tests\ndescription: "))
        lines = pdv_lines(text)
        self.assertGreater(len(lines), 2)
        self.check_lines(lines)

    def check_lines(self, lines):
        _, parsers = cli.build_parser(cli.discover())
        for line in lines:
            words = shlex.split(line)[1:]
            if words[:1] in (["<command>"], ["help"]):
                continue
            path = ()
            while words and path + (words[0],) in parsers:
                path += (words.pop(0),)
            group = path in cli.GROUPS and not words  # `pdv svc`, a group named in the prose
            self.assertTrue(path and (group or parsers[path].get_default("_command")),
                            f"`{line}` names no pdv command")
            options = parsers[path]._option_string_actions
            for word in words:
                if word == "--":
                    break
                if word.startswith("-"):
                    self.assertIn(word.split("=", 1)[0], options, f"`{line}`: pdv {' '.join(path)} has no {word}")

    def test_it_is_an_agent_skill_inside_a_claude_plugin(self):
        text = skill.text()
        self.assertTrue(text.startswith("---\nname: pdv\ndescription: "))
        manifest = json.loads((selfcopy.CODE / skill.PLUGIN / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(manifest["name"], "pdv")

    def test_it_travels_with_pdvs_copy(self):
        self.assertIn(skill.SKILL, selfcopy.files())
        self.assertIn(skill.PR_TESTS, selfcopy.files())
        self.assertIn(skill.PLUGIN / ".claude-plugin/plugin.json", selfcopy.files())

    def test_help_agents_prints_it_as_markdown(self):
        status, out, _ = Sandbox(self).run(FakeRunner(), "help", "agents")
        self.assertEqual(status, 0)
        self.assertTrue(out.startswith("# Working in a Penpot workspace that pdv runs"))
        self.assertIn("# Testing a pull request in the browser", out)
        self.assertNotIn("description:", out)


if __name__ == "__main__":
    unittest.main()
