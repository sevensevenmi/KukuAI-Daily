import json
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _loader import FakeHttp, load_script


KD = load_script("kuku_daily_tasks", "kuku_daily.py")


def userreport():
    return (200, {"errno": 0, "data": {"bdstoken": "bdstoken-x", "uk": "123456"}})


def task_list(tasks):
    return (200, {"errno": 0, "data": {"result": {"list": tasks}}})


def homepage(signed=True, days=3, awards=None):
    return (200, {"errno": 0, "data": {
        "signed_today": signed,
        "continuous_days": days,
        "continuous_awards": awards if awards is not None else [
            {"day": 3, "prize": "随机积分", "state": 1},
            {"day": 7, "prize": "会员天卡", "state": 2},
            {"day": 15, "prize": "会员周卡", "state": 0},
        ],
    }})


class TaskCenterTests(unittest.TestCase):
    def test_run_activity_tasks_reports_non_invite_and_claims_rewards(self):
        client = FakeHttp([
            userreport(),
            task_list([
                {"task_type": "249", "task_name": "与库库聊聊热门话题", "task_status": 0, "task_id_str": "tid-249"},
                {"task_type": "250", "task_name": "邀请好友", "task_status": 0, "task_id_str": "tid-250"},
                {"task_type": "251", "task_name": "浏览知识广场", "task_status": 1, "task_id_str": "tid-251"},
            ]),
            (200, {"errno": 0, "data": {"task_status": 1}}),
            task_list([
                {"task_type": "249", "task_name": "与库库聊聊热门话题", "task_status": 1, "task_id_str": "tid-249"},
                {"task_type": "250", "task_name": "邀请好友", "task_status": 0, "task_id_str": "tid-250"},
                {"task_type": "251", "task_name": "浏览知识广场", "task_status": 1, "task_id_str": "tid-251"},
            ]),
            homepage(signed=True, days=3),
            (200, {"errno": 0, "data": {}}),
            homepage(signed=True, days=3),
        ])
        with mock.patch.object(KD, "http", client):
            summary = KD.run_activity_tasks("BDUSS-test", "web-token", [], None, "", "pc")
        self.assertTrue(summary["ok"])
        self.assertEqual("kuku_signin_30_pc", summary["task_from"])
        self.assertEqual(["249"], [x["task_type"] for x in summary["completed"]])
        self.assertEqual(["249"], summary.get("confirmed"))
        self.assertEqual(["250"], [x["task_type"] for x in summary["skipped"]])
        self.assertEqual([3], summary["rewards_claimed"])
        complete_calls = [c for c in client.calls if "/activity/taskcomplete" in c["url"]]
        self.assertEqual(1, len(complete_calls))
        body = json.loads(complete_calls[0]["body"].decode("utf-8"))
        self.assertEqual("CONVERSATION_DAILY_TASK", body["event_type"])
        self.assertEqual("kuku_signin_30_pc", body["task_from"])
        self.assertEqual("tid-249", body["task_id_str"])
        reward_calls = [c for c in client.calls if "/kukuai30/claimreward" in c["url"]]
        self.assertEqual(1, len(reward_calls))
        self.assertEqual("3", parse_qs(urlsplit(reward_calls[0]["url"]).query)["day"][0])
        self.assertEqual("123456", parse_qs(urlsplit(reward_calls[0]["url"]).query)["uid"][0])

    def test_run_activity_tasks_handles_empty_list(self):
        client = FakeHttp([userreport(), task_list([]), homepage(awards=[])])
        with mock.patch.object(KD, "http", client):
            summary = KD.run_activity_tasks("BDUSS-test", "web-token", [], None, "", "web")
        self.assertTrue(summary["ok"])
        self.assertEqual("kuku_signin_30_web", summary["task_from"])
        self.assertEqual([], summary["completed"])
        self.assertEqual("任务中心暂无待办", summary["message"])

    def test_run_lottery_uses_remaining_count(self):
        client = FakeHttp([
            (200, {"errno": 0, "data": {"lottery_cnt": 2}}),
            (200, {"errno": 0, "data": {}}),
            (200, {"errno": 0, "data": {}}),
        ])
        with mock.patch.object(KD, "http", client):
            result = KD.run_lottery(
                KD.activity_headers("BDUSS-test", "web-token", [], ""), "123456", None)
        self.assertTrue(result["ok"])
        self.assertEqual(2, result["before"])
        self.assertEqual(2, result["drawn"])
        self.assertEqual(0, result["after"])
        commits = [c for c in client.calls if "/lotterycommit" in c["url"]]
        self.assertEqual(2, len(commits))
        body = json.loads(commits[0]["body"].decode("utf-8"))
        self.assertEqual(KD.LOTTERY_TID, body["tid"])
        self.assertEqual(1, body["cnt"])

    def test_run_lottery_no_tickets(self):
        client = FakeHttp([(200, {"errno": 0, "data": {"lottery_cnt": 0}})])
        with mock.patch.object(KD, "http", client):
            result = KD.run_lottery(
                KD.activity_headers("BDUSS-test", "web-token", [], ""), "123456", None)
        self.assertTrue(result["ok"])
        self.assertEqual(0, result["drawn"])
        self.assertIn("暂无抽奖次数", result["message"])


if __name__ == "__main__":
    unittest.main()
