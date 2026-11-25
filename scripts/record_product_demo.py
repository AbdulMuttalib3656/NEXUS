"""NEXUS Final Product Video Recording Automation.

Automates the real NEXUS product application running at http://127.0.0.1:8000
using Playwright and Chromium. Generates a high-definition video artifact (60-90s)
in both WebM and MP4 formats, plus high-resolution screenshots capturing:
1. Hub overview with live Docker & LLM indicators
2. Substantial Build New software specification (Personal Finance & Expense Analytics Platform)
3. Live autonomous state machine lifecycle execution (PLAN -> IMPLEMENT -> TEST -> VERIFY -> RELEASE)
4. MANDATORY REAL ARTIFACT: Dynamic tree, multi-module project, substantial source code inspection
5. Real verification results, containerized Independent Evaluator certification, and Git diff
6. Final Engineering Mission Report and clean Hub closing frame (NO HISTORY TABLE SHOWN)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
VIDEOS_DIR = ROOT / "artifacts" / "videos"
SCREENSHOTS_DIR = ROOT / "artifacts" / "screenshots"
FFMPEG_BIN = Path(imageio_ffmpeg.get_ffmpeg_exe())

VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)


def record_demo() -> tuple[Path, Path]:
    print("Starting Playwright Chromium session...")
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--window-size=1920,1080",
                "--hide-scrollbars",
            ],
        )

        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(VIDEOS_DIR),
            record_video_size={"width": 1920, "height": 1080},
        )

        page = context.new_page()
        page.on("console", lambda m: print(f"BROWSER: {m.text}"))
        page.on("pageerror", lambda e: print(f"PAGEERROR: {e}"))

        # ----------------------------------------------------------------------
        # 1. 0:00 - 0:06 | NEXUS HUB
        # ----------------------------------------------------------------------
        print("[0:00] Loading NEXUS Hub at http://127.0.0.1:8000 ...")
        page.goto("http://127.0.0.1:8000", wait_until="networkidle")
        page.evaluate("if (typeof checkSystemHealth === 'function') checkSystemHealth();")

        # Wait for system health indicators to resolve
        try:
            page.wait_for_selector("#lbl-docker:has-text('Online')", timeout=15000)
        except Exception:
            page.evaluate("if (typeof checkSystemHealth === 'function') checkSystemHealth();")
            page.wait_for_selector("#lbl-docker:has-text('Online')", timeout=15000)
        page.wait_for_timeout(1000)

        page.screenshot(path=str(SCREENSHOTS_DIR / "01_nexus_hub.png"))
        print("[0:03] Captured 01_nexus_hub.png")
        page.wait_for_timeout(2500)

        # ----------------------------------------------------------------------
        # 2. 0:06 - 0:16 | NEW SOFTWARE REQUIREMENT (BUILD NEW)
        # ----------------------------------------------------------------------
        print("[0:06] Navigating to Build New workflow...")
        page.click("#nav-btn-build")
        page.wait_for_selector("#tab-build[style*='display: block'], #tab-build.active", timeout=5000)
        page.wait_for_timeout(800)

        # Fill natural-language project specification
        print("[0:09] Entering substantial software specification...")
        spec_text = (
            "Build a personal finance and expense analytics platform with users, "
            "categories, transactions, monthly summaries, budget alerts, and spending trends."
        )
        page.fill("#input-build-desc", spec_text)
        page.wait_for_timeout(600)

        # Fill project name
        page.fill("#input-build-name", "expense-analytics-platform")
        page.wait_for_timeout(1200)

        page.screenshot(path=str(SCREENSHOTS_DIR / "02_build_new_requirement.png"))
        print("[0:12] Captured 02_build_new_requirement.png")
        page.wait_for_timeout(1500)

        # ----------------------------------------------------------------------
        # 3. 0:16 - 0:38 | LIVE AUTONOMOUS LIFECYCLE EXECUTION
        # ----------------------------------------------------------------------
        print("[0:16] Launching real Build New Mission...")
        page.click("#btn-submit-build")

        # Automatically switches to active view
        page.wait_for_selector("#active-mission-view[style*='display: block']", timeout=15000)
        print("[0:18] Mission registered and running!")

        # Follow lifecycle execution up to 300 seconds
        t0 = time.time()
        screenshot_3_taken = False
        last_state = ""
        mission_id = ""

        # Retrieve active mission ID from page
        for _ in range(20):
            try:
                m_text = page.inner_text("#view-mission-id").strip()
                if m_text and m_text != "nexus-m-..." and not m_text.startswith("Loading"):
                    mission_id = m_text
                    break
            except Exception:
                pass
            page.wait_for_timeout(1000)

        print(f"[0:20] Active Mission ID detected: {mission_id}")

        terminal_states = {"RELEASE", "FAILED", "ROLLBACK", "CANCELLED"}
        reached_terminal = False

        while time.time() - t0 < 300:
            badge_text = page.inner_text("#view-mission-badge").strip()
            if badge_text != last_state:
                print(f"       -> Lifecycle State: {badge_text} ({int(time.time() - t0)}s elapsed)")
                last_state = badge_text

            if badge_text in ("IMPLEMENT", "TEST") and not screenshot_3_taken:
                page.wait_for_timeout(800)
                page.screenshot(path=str(SCREENSHOTS_DIR / "03_live_lifecycle.png"))
                print(f"[0:25] Captured 03_live_lifecycle.png at state {badge_text}")
                screenshot_3_taken = True

            if badge_text in terminal_states:
                # Also verify status is terminal so independent evaluator has finished
                if mission_id:
                    try:
                        import urllib.request
                        import json
                        chk_url = f"http://127.0.0.1:8000/api/v1/missions/{mission_id}"
                        chk_req = urllib.request.urlopen(chk_url)
                        chk_data = json.loads(chk_req.read().decode("utf-8"))
                        if chk_data.get("status") in ("completed", "failed", "cancelled"):
                            reached_terminal = True
                            print(f"       -> Mission reached terminal status: {chk_data.get('status')} (State: {badge_text})")
                            page.wait_for_timeout(3000)
                            break
                        else:
                            print(f"       -> State is {badge_text}, awaiting evaluator completion (status: {chk_data.get('status')})...")
                    except Exception:
                        pass
                else:
                    reached_terminal = True
                    break

            page.wait_for_timeout(1500)

        assert reached_terminal, f"Mission did not reach a terminal state within 300 seconds! Last state: {last_state}"
        assert last_state == "RELEASE", f"Mission terminated in non-RELEASE state: {last_state}! ABORTING RECORDING."

        # Fetch mission record from API and verify all acceptance criteria
        import urllib.request
        import json

        api_url = f"http://127.0.0.1:8000/api/v1/missions/{mission_id}"
        req = urllib.request.urlopen(api_url)
        mission_data = json.loads(req.read().decode("utf-8"))

        print("\n================ VERIFYING MISSION ACCEPTANCE ================")
        print(f"Mission ID: {mission_id}")
        print(f"Current State: {mission_data.get('current_state')}")
        print(f"Status: {mission_data.get('status')}")
        print(f"Verification: {mission_data.get('verification', {}).get('passed')}")
        print(f"Evaluator Passed: {mission_data.get('evaluator', {}).get('passed')}")
        print(f"Divergence: {mission_data.get('evaluator', {}).get('divergence_detected')}")
        print(f"Test Results: {mission_data.get('test_results')}")
        print("=============================================================\n")

        assert mission_data.get("current_state") == "RELEASE", f"Current state is {mission_data.get('current_state')}, expected RELEASE!"
        assert mission_data.get("status") == "completed", f"Status is {mission_data.get('status')}, expected completed!"
        assert mission_data.get("verification", {}).get("passed") is True, f"Verifier rejected: {mission_data.get('verification')}"
        assert mission_data.get("evaluator", {}).get("passed") is True, f"Independent evaluator rejected: {mission_data.get('evaluator')}"
        assert mission_data.get("evaluator", {}).get("divergence_detected") is False, "Divergence detected in evaluator!"

        test_res = mission_data.get("test_results", {})
        assert test_res.get("passed_count", 0) > 0, f"No passing tests in test_results: {test_res}"
        assert test_res.get("failed_count", 0) == 0, f"Failures present in test_results: {test_res}"

        build_path = mission_data.get("config_overrides", {}).get("project_path") or mission_data.get("repository_source", {}).get("path")
        assert build_path and os.path.exists(build_path), f"Build path {build_path} does not exist!"
        src_files = list(Path(build_path).glob("src/**/*.py"))
        assert len(src_files) >= 3, f"Expected >= 3 source files in {build_path}, found {len(src_files)}!"
        test_files = list(Path(build_path).glob("tests/**/test_*.py"))
        assert len(test_files) >= 1, f"Expected >= 1 test file in {build_path}, found {len(test_files)}!"

        print(">>> ALL MISSION ACCEPTANCE ASSERTIONS SATISFIED! PROCEEDING TO ARTIFACT INSPECTION.")

        # ----------------------------------------------------------------------
        # 4. 0:38 - 0:54 | MANDATORY: ACTUAL GENERATED SOFTWARE ARTIFACT
        # ----------------------------------------------------------------------
        print("[0:38] Opening Project Artifact Inspector...")
        page.click("#btn-open-artifact")
        page.wait_for_selector("#modal-artifact[style*='display: flex']", timeout=8000)
        page.wait_for_timeout(1200)

        # Click on substantial analytics source file
        print("[0:41] Selecting src/analytics.py in Artifact Inspector...")
        analytics_file = page.locator(".artifact-file-entry", has_text="analytics.py")
        if analytics_file.count() > 0:
            analytics_file.first.click()
        else:
            app_file = page.locator(".artifact-file-entry", has_text="app.py")
            if app_file.count() > 0:
                app_file.first.click()

        page.wait_for_timeout(2000)
        page.screenshot(path=str(SCREENSHOTS_DIR / "04_artifact_code_view.png"))
        print("[0:45] Captured 04_artifact_code_view.png")

        # Scroll smoothly through the real generated code
        print("[0:46] Scrolling through generated implementation code...")
        page.evaluate("""
            const el = document.getElementById('artifact-viewer-content');
            if (el) el.scrollBy({ top: 180, behavior: 'smooth' });
        """)
        page.wait_for_timeout(2500)

        # Also select src/app.py to demonstrate multi-module architecture
        print("[0:49] Selecting src/app.py...")
        app_file = page.locator(".artifact-file-entry", has_text="app.py")
        if app_file.count() > 0:
            app_file.first.click()
            page.wait_for_timeout(2000)

        # Close Artifact modal
        print("[0:52] Closing Artifact modal...")
        page.click("#modal-artifact button:has-text('✕ Close')")
        page.wait_for_timeout(1000)

        # ----------------------------------------------------------------------
        # 5. 0:54 - 1:04 | TESTING & INDEPENDENT VERIFICATION
        # ----------------------------------------------------------------------
        print("[0:54] Inspecting Verification, Evaluator, and Tests...")
        page.evaluate("window.scrollBy({ top: 400, behavior: 'smooth' })")
        page.wait_for_timeout(2000)

        page.screenshot(path=str(SCREENSHOTS_DIR / "05_verification_evaluator.png"))
        print("[0:58] Captured 05_verification_evaluator.png")
        page.wait_for_timeout(4000)

        # ----------------------------------------------------------------------
        # 6. 1:04 - 1:12 | GIT REPOSITORY CHANGES
        # ----------------------------------------------------------------------
        print("[1:04] Inspecting Git Diff & Commit...")
        page.evaluate("window.scrollBy({ top: 350, behavior: 'smooth' })")
        page.wait_for_timeout(1500)

        page.screenshot(path=str(SCREENSHOTS_DIR / "06_git_diff.png"))
        print("[1:07] Captured 06_git_diff.png")
        page.wait_for_timeout(3500)

        # ----------------------------------------------------------------------
        # 7. 1:12 - 1:20 | FINAL ENGINEERING REPORT & CLOSING (NO HISTORY TABLE)
        # ----------------------------------------------------------------------
        print("[1:12] Opening Final Certified Engineering Report...")
        page.evaluate("window.scrollTo({ top: 0, behavior: 'smooth' })")
        page.wait_for_timeout(1000)

        page.click("#btn-open-report")
        page.wait_for_selector("#modal-report[style*='display: flex']", timeout=5000)
        page.wait_for_timeout(2500)

        page.screenshot(path=str(SCREENSHOTS_DIR / "07_final_report.png"))
        print("[1:16] Captured 07_final_report.png")
        page.wait_for_timeout(3000)

        # Close report modal
        print("[1:19] Closing report modal...")
        page.click("#modal-report button:has-text('✕ Close')")
        page.wait_for_timeout(800)

        # Return to Hub for clean closing frame (NO HISTORY TABLE SHOWN)
        print("[1:20] Returning to Hub for closing overview...")
        page.click("#nav-btn-hub")
        page.wait_for_timeout(3000)

        # Finish recording
        print("Finalizing video recording...")
        video = page.video
        context.close()
        raw_video_path = Path(video.path())
        browser.close()

    # Destination video path
    final_webm = VIDEOS_DIR / "nexus_final_product_demo.webm"
    if final_webm.exists():
        final_webm.unlink()
    shutil.move(str(raw_video_path), str(final_webm))
    print(f"Saved primary WebM video to: {final_webm}")

    # Convert to standard MP4 with H.264 encoding using FFmpeg 7.1
    final_mp4 = VIDEOS_DIR / "nexus_final_product_demo.mp4"
    if FFMPEG_BIN.exists():
        if final_mp4.exists():
            final_mp4.unlink()
        cmd = [
            str(FFMPEG_BIN),
            "-y",
            "-i",
            str(final_webm),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "medium",
            "-crf",
            "18",
            str(final_mp4),
        ]
        print("Converting WebM to MP4 with H.264 encoding...")
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print(f"Saved MP4 video to: {final_mp4}")
        else:
            print(f"FFmpeg conversion warning: {res.stderr[:300]}")

    return final_webm, final_mp4


if __name__ == "__main__":
    record_demo()
