"""CPU contract, failure-path and artifact audit for the selected SWE data."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import reconstruct_easy13 as p

DATA = p.ROOT / "EXP/EXP005/reconstructed/easy13-20261119-100809"


class Contracts(unittest.TestCase):
    def test_exact_timing_selection(self):
        selected = p.selected_ids(p.read(p.SELECTION_SOURCE))
        self.assertEqual(len(selected),13)
        self.assertEqual(p.SECONDS["fastapi_13920"],599)
        self.assertNotIn("fastapi_14372",selected)

    def test_missing_duplicate_selection_rejected(self):
        text = p.read(p.SELECTION_SOURCE)
        with self.assertRaises(ValueError): p.selected_ids("")
        line=next(l for l in text.splitlines() if "`requests_7315`" in l)
        with self.assertRaises(ValueError): p.selected_ids(text+"\n"+line)

    def test_path_escape_rejected(self):
        for path in ["../escape.py", "C:/outside.py", "/outside.py"]:
            with self.assertRaises(ValueError): p.safe_path(DATA,path)
        self.assertEqual(p.safe_path(DATA,"tests/file.py"), (DATA/"tests/file.py").resolve())

    def test_empty_failed_and_interrupted_not_accepted(self):
        good=dict(exit_code=0,junit=dict(total=2,failed=0,errors=0,skipped=0))
        bad=dict(exit_code=1,junit=dict(total=2,failed=1,errors=0,skipped=0))
        acceptance=dict(baseline=bad,patched=good)
        self.assertTrue(p.accepted([dict(exit_code=0)],acceptance))
        for focused in [[],[dict(exit_code=5)],[dict(exit_code=None)]]:
            self.assertFalse(p.accepted(focused,acceptance))
        for status in [dict(exit_code=0,junit=dict(total=0)),dict(exit_code=1,junit=dict(total=1,failed=1)),dict(exit_code=0,junit=dict(total=1,skipped=1)),dict(exit_code=None)]:
            self.assertFalse(p.accepted([dict(exit_code=0)],dict(baseline=bad,patched=status)))
        self.assertFalse(p.accepted([dict(exit_code=0)],dict(baseline=good,patched=good)))
        self.assertFalse(p.accepted([dict(exit_code=0)],dict(baseline=dict(exit_code=1,junit=dict(total=1,errors=1)),patched=good)))

    def test_fixture_failure_requires_actual_product_evidence(self):
        self.assertFalse(p.confirm_expected_fixture_bug("fastapi_14485",dict(exit_code=1,junit=dict(errors=2,failed=0,skipped=0),stdout="ModuleNotFoundError")))
        m=json.loads(p.read(DATA/"manifest.json"));v=json.loads(p.read(p.ROOT/m["records"]["fastapi_14485"]["directory"]/"validation.json"))
        self.assertTrue(p.confirm_expected_fixture_bug("fastapi_14485",v["acceptance"]["baseline"]))
        self.assertFalse(p.confirm_expected_fixture_bug("different_task",v["acceptance"]["baseline"]))

    def test_unified_diff_format_repair_keeps_test_body(self):
        diff="--- a/tests/test_new.py\n+++ b/tests/test_new.py\n@@ -0,0 +1,2 @@\n+def test_new():\n+    assert 2 == 2\n--- a/tests/test_old.py\n+++ b/tests/test_old.py\n@@ -1,2 +1,2 @@\n def test_old():\n-    assert False\n+    assert True\n"
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/"tests").mkdir()
            # Match the CRLF snapshots used by the inherited Windows patch runner.
            (root/"tests/test_old.py").write_bytes(b"def test_old():\r\n    assert False\r\n")
            repaired=p.normalize_test_diff(diff,root)
            self.assertEqual([l for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")], [l for l in repaired.splitlines() if l.startswith("+") and not l.startswith("+++")])
            self.assertEqual(p.apply_patch(root,repaired)["exit_code"],0)
            self.assertEqual(p.read(root/"tests/test_new.py"),"def test_new():\n    assert 2 == 2\n")
            self.assertEqual(p.read(root/"tests/test_old.py"),"def test_old():\n    assert True\n")
            self.assertEqual(set(p.test_targets(diff,root)),{"tests/test_new.py::test_new","tests/test_old.py::test_old"})

    def test_bad_tool_calls_and_unobserved_edits_rejected(self):
        trajectory=json.loads(p.read(p.EXISTING/"trajectory.json"));base=trajectory["messages"];tools=trajectory["tools"]
        p.check_messages(base,tools)
        edited=next(i for i,m in enumerate(base) if m.get("tool_calls",[{}])[0].get("function",{}).get("name")=="edit_file")
        for change in ["missing_arg","extra_arg","wrong_type","unseen_old","bad_pair","unfinished"]:
            messages=copy.deepcopy(base);fn=messages[edited]["tool_calls"][0]["function"];args=json.loads(fn["arguments"])
            if change=="missing_arg": del args["new_string"]
            if change=="extra_arg": args["unexpected"]=True
            if change=="wrong_type": args["filepath"]=5
            if change=="unseen_old": args["old_string"]="UNOBSERVED_SENTINEL"
            if change=="bad_pair": messages[edited+1]["tool_call_id"]="wrong"
            if change=="unfinished": messages.pop()
            fn["arguments"]=json.dumps(args)
            with self.assertRaises((AssertionError,KeyError,TypeError,ValueError),msg=change): p.check_messages(messages,tools)

    def test_failed_tasks_never_published_as_complete_dataset(self):
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)
            manifest=p.merge(output,list(p.SECONDS),{"requests_7315":dict(ready=False)})
            self.assertFalse(manifest["complete"])
            self.assertEqual(manifest["total_task_count"],1)
            self.assertFalse((output/"train.jsonl").exists())
            self.assertTrue((output/"train.partial.jsonl").is_file())
        first_failed=next((DATA/"requests_7315").glob("*/train.candidate.jsonl")).parent
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                p.merge(Path(directory),list(p.SECONDS),{"requests_7315":dict(ready=True,directory=str(first_failed))})


class Artifacts(unittest.TestCase):
    def test_all_13_tasks_and_original_data_unchanged(self):
        manifest=json.loads(p.read(DATA/"manifest.json"))
        self.assertTrue(manifest["complete"])
        self.assertEqual(manifest["excluded_from_training"],[])
        self.assertEqual(len(manifest["records"]),12)
        self.assertEqual(p.sha((p.EXISTING/"train.jsonl").read_bytes()),p.EXISTING_SHA)
        raw=(DATA/"train.jsonl").read_bytes();self.assertEqual(p.sha(raw),manifest["training_sha256"])
        rows=[json.loads(s) for s in raw.decode().splitlines()]
        self.assertEqual(len(rows),94);self.assertEqual({r["instance_id"] for r in rows},set(p.SECONDS))
        original=[r for r in rows if r["instance_id"]=="fastapi_14448"]
        self.assertEqual(original,[json.loads(s) for s in p.read(p.EXISTING/"train.jsonl").splitlines()])
        tasks=[json.loads(s) for s in p.read(DATA/"swe_tasks.jsonl").splitlines()]
        self.assertEqual(len(tasks),13)
        self.assertEqual({t["instance_id"] for t in tasks},set(p.SECONDS))
        self.assertTrue(all(t["problem_statement"] and t["patch"] and "test_patch" not in t for t in tasks))

    def test_every_new_observation_and_patch_replayed(self):
        manifest=json.loads(p.read(DATA/"manifest.json"))
        tasks={t["instance_id"]:t for t in map(json.loads,p.read(p.WS/"tasks/tasks.sanitized.jsonl").splitlines())}
        for iid,record in manifest["records"].items():
            with self.subTest(instance=iid):
                directory=p.ROOT/record["directory"];trajectory=json.loads(p.read(directory/"trajectory.json"));v=json.loads(p.read(directory/"validation.json"));meta=trajectory["metadata"]
                self.assertTrue(record["ready"]);self.assertTrue(p.accepted(v["focused"],v["acceptance"]))
                self.assertFalse(meta["is_original_teacher_trace"]);self.assertFalse(meta["official_harness_executed"])
                self.assertEqual(meta["base_commit"],tasks[iid]["base_commit"])
                self.assertEqual(meta["source_sha256"],p.sha((p.WS/"runs"/iid/"trajectory.json").read_bytes()))
                self.assertEqual(meta["patch_sha256"],p.sha((directory/"candidate.patch").read_bytes()))
                self.assertEqual(meta["frozen_messages_sha256"],p.sha(json.dumps(trajectory["messages"],ensure_ascii=False)))
                p.check_messages(trajectory["messages"],trajectory["tools"])
                cache=p.WS/"repo_cache"/tasks[iid]["repo"].replace("/","__");files={};before={}
                def get(path):
                    if path not in files:
                        code=subprocess.run(["git","-C",str(cache),"show",meta["base_commit"]+":"+path],capture_output=True,check=True).stdout.decode("utf-8")
                        files[path]=code;before[path]=code
                    return files[path]
                for n,action in enumerate(trajectory["actions"],1):
                    args=action["arguments"];obs=action["result"];name=action["name"]
                    if name=="read_file":
                        content=get(args["filepath"]);expected="".join(content.splitlines(True)[args["start_line"]-1:args["end_line"]])
                        self.assertEqual(obs["content"],expected)
                    if name=="edit_file":
                        current=get(args["filepath"]);self.assertEqual(current.count(args["old_string"]),1)
                        files[args["filepath"]]=current.replace(args["old_string"],args["new_string"],1)
                    if name=="run_command":
                        log=json.loads(p.read(directory/"observations"/f"command-{n}.json"))
                        self.assertEqual(args["command"],log["command"]);self.assertEqual(obs["stdout"],log["stdout"][:6000]);self.assertEqual(obs["stderr"],log["stderr"][:3000]);self.assertEqual(obs["exit_code"],log["exit_code"])
                for path in p.patch_paths(p.read(directory/"candidate.patch")):
                    self.assertEqual(files[path],p.read(directory/"replay/workspace"/path))
                # Every training read came from the declared baseline, never the grader tree.
                train=p.read(directory/"train.jsonl")
                self.assertNotIn("verification/workspace",train);self.assertNotIn("test-patch-format-normalized",train)


if __name__=="__main__": unittest.main(verbosity=2)
