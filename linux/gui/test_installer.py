"""The Linux installer on a made-up RS Re-ARMed folder: what it finds, installs, updates and removes (installer.py), as
the Mac app's tests (app/Tests/SongBridgeAppTests/InstallerTests.swift), and the desktop entry its launcher
(rearmed-songbridge) writes. No window and no game needed:

    python3 -m unittest discover -s linux/gui -p 'test_*.py'
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import installer as inst  # noqa: E402


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="songbridge-app-")
        self.home = os.path.join(self.root, "home")
        os.makedirs(self.home)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def library(self, version, name="lib"):
        path = os.path.join(self.root, name + ".so")
        data = b"\x7fELF" + b"\x07" * 100
        if version is not None:
            data += b"songbridge-version:" + version.encode() + b"\0" + b"\x09" * 20
        with open(path, "wb") as f:
            f.write(data)
        return path

    def game(self):
        os.makedirs(os.path.join(self.home, "game", "dlc"), exist_ok=True)

    def installed(self):
        return os.path.join(self.home, "mods", "songbridge.so")

    def make(self, version="1.2.3", name="lib", running=False, bundled=True):
        return inst.Installer(bundled=self.library(version, name) if bundled else "", home=self.home,
                              game_is_running=lambda: running)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_extended_tones_setting(self):
        self.game()
        i = self.make()
        i.refresh()
        self.assertFalse(i.extended_tones)
        i.set_extended_tones(True)
        self.assertTrue(i.extended_tones)
        self.assertEqual(self.read(i.settings_path),
                         "# Re-ARMed Song Bridge's settings: the game reads them when it starts\nextended_tones = on\n")
        # other lines stay as they are; the mod's reading of a value
        with open(i.settings_path, "w") as f:
            f.write("# mine\nother = 1\n  Extended_Tones=yes # comment\n")
        i.refresh()
        self.assertTrue(i.extended_tones)
        i.set_extended_tones(False)
        self.assertEqual(self.read(i.settings_path), "# mine\nother = 1\nextended_tones = off\n")
        i.refresh()
        self.assertFalse(i.extended_tones)
        self.assertFalse(os.path.exists(i.settings_path + ".new"))

    def test_hide_duplicates_setting(self):
        self.game()
        i = self.make()
        i.refresh()
        self.assertTrue(i.hide_duplicates)  # on without the line, as the mod reads it
        i.set_hide_duplicates(False)
        self.assertFalse(i.hide_duplicates)
        self.assertEqual(self.read(i.settings_path),
                         "# Re-ARMed Song Bridge's settings: the game reads them when it starts\n"
                         "hide_duplicate_feedpaks = off\n")
        i.refresh()
        self.assertFalse(i.hide_duplicates)
        # beside the other setting, which stays as it is
        i.set_extended_tones(True)
        i.set_hide_duplicates(True)
        self.assertEqual(self.read(i.settings_path),
                         "# Re-ARMed Song Bridge's settings: the game reads them when it starts\n"
                         "hide_duplicate_feedpaks = on\nextended_tones = on\n")
        i.refresh()
        self.assertTrue(i.hide_duplicates and i.extended_tones)
        with open(i.settings_path, "w") as f:
            f.write("Hide_Duplicate_Feedpaks = no # comment\n")
        i.refresh()
        self.assertFalse(i.hide_duplicates)
        with open(i.settings_path, "w") as f:
            f.write("hide_duplicate_feedpaks =\n")
        i.refresh()
        self.assertFalse(i.hide_duplicates)  # (no value: not on, as the mod reads it)

    def test_no_game(self):
        i = self.make()
        i.refresh()
        self.assertEqual(i.state, inst.NO_REARMED)
        self.assertIsNone(i.songs_folder)

    def test_install_then_remove(self):
        self.game()
        i = self.make()
        i.refresh()
        self.assertEqual(i.state, inst.NOT_INSTALLED)
        i.install()
        self.assertEqual((i.state, i.version), (inst.INSTALLED, "1.2.3"))
        self.assertEqual(i.message, "Installed. Start RS Re-ARMed to use it.")
        self.assertTrue(inst.same_file(self.installed(), i.bundled))
        self.assertTrue(os.access(self.installed(), os.X_OK))
        self.assertFalse(os.path.exists(self.installed() + ".new"))
        self.assertEqual(i.songs_folder, os.path.join(self.home, "game", "dlc"))
        i.uninstall()
        self.assertEqual(i.state, inst.NOT_INSTALLED)
        self.assertFalse(os.path.exists(self.installed()))
        self.assertTrue(os.path.isdir(os.path.join(self.home, "game", "dlc")))  # the songs stay

    def test_update_and_newer(self):
        self.game()
        old = self.make("1.0.0", "old")
        old.install()
        new = self.make("1.10.0", "new")
        new.refresh()
        self.assertEqual((new.state, new.version), (inst.UPDATE_AVAILABLE, "1.0.0"))  # 1.10.0 is newer, by numbers
        new.install()
        self.assertEqual((new.state, new.version), (inst.INSTALLED, "1.10.0"))
        old.refresh()
        self.assertEqual((old.state, old.version), (inst.NEWER_INSTALLED, "1.10.0"))  # never the older over it

    def test_a_mod_from_before_versions(self):
        self.game()
        os.makedirs(os.path.dirname(self.installed()))
        shutil.copyfile(self.library(None, "plain"), self.installed())
        i = self.make("0.1.0")
        i.refresh()
        self.assertEqual((i.state, i.version), (inst.UPDATE_AVAILABLE, "unknown"))

    def test_not_while_the_game_runs(self):
        self.game()
        i = self.make("1.0.0", running=True)
        i.refresh()
        i.install()
        self.assertEqual(i.state, inst.NOT_INSTALLED)
        self.assertEqual(i.message, "Quit RS Re-ARMed first.")
        self.assertFalse(os.path.exists(self.installed()))

    def test_built_without_the_mod(self):
        self.game()
        i = self.make(bundled=False)
        i.refresh()
        self.assertEqual(i.state, inst.NO_BUNDLED_LIBRARY)

    def test_versions(self):
        self.assertTrue(inst.is_newer("1.10.0", "1.9.9"))
        self.assertTrue(inst.is_newer("0.3.1", "0.3.0"))
        self.assertFalse(inst.is_newer("0.3.0", "0.3.0"))
        self.assertFalse(inst.is_newer("unknown", "0.1.0"))
        self.assertFalse(inst.is_newer("1.0.0", "1.0.0.1"))

    def test_home(self):
        self.assertEqual(inst.default_home({"RS_NATIVE_HOME": "/x/home", "XDG_DATA_HOME": "/d"}), "/x/home")
        self.assertEqual(inst.default_home({"XDG_DATA_HOME": "/d"}), "/d/rs-rearmed")
        self.assertEqual(inst.default_home({"XDG_DATA_HOME": "relative"}),
                         os.path.join(os.path.expanduser("~"), ".local", "share", "rs-rearmed"))


class LauncherTests(unittest.TestCase):
    """The launcher (rearmed-songbridge) and the desktop entry it writes for the window's icon, in a made-up data
    folder, with a python3 that only notes that it was started in place of the app"""
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="songbridge-launcher-")
        self.data = os.path.join(self.root, "data")
        self.entry = os.path.join(self.data, "applications", "rearmed-songbridge.desktop")
        self.icon = os.path.join(self.data, "icons", "hicolor", "scalable", "apps", "rearmed-songbridge.svg")
        self.kept = os.path.join(self.data, "rearmed-songbridge", "Re-ARMed_Song_Bridge.AppImage")
        bin_dir = os.path.join(self.root, "bin")
        os.makedirs(bin_dir)
        self.started = os.path.join(self.root, "started")
        with open(os.path.join(bin_dir, "python3"), "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "%s"\n' % self.started)
        os.chmod(os.path.join(bin_dir, "python3"), 0o755)
        self.env = dict(os.environ, XDG_DATA_HOME=self.data, PATH=bin_dir + os.pathsep + os.environ.get("PATH", ""))
        self.env.pop("APPIMAGE", None)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def run_launcher(self, *args, **env):
        return subprocess.run([os.path.join(HERE, "rearmed-songbridge"), *args], env=dict(self.env, **env),
                              capture_output=True, text=True, timeout=30)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_hidden_entry_when_there_is_none(self):
        r = self.run_launcher()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("app.py", self.read(self.started))
        entry = self.read(self.entry)
        self.assertIn("NoDisplay=true\n", entry)
        self.assertIn("Icon=%s\n" % self.icon, entry, "the icon by its path, which Plasma's taskbar reads as it is")
        self.assertIn("X-Rearmed-Songbridge-Window-Icon=true\n", entry)
        self.assertIn("StartupWMClass=rearmed-songbridge\n", entry)
        self.assertIn('Exec="%s"\n' % os.path.join(HERE, "rearmed-songbridge"), entry)
        self.assertEqual(self.read(self.icon), self.read(os.path.join(HERE, "icon.svg")))
        self.assertFalse(os.path.exists(self.entry + ".new"))

    def test_hidden_entry_starts_the_appimage(self):
        image = os.path.join(self.root, "Re-ARMed_Song_Bridge-x86_64.AppImage")
        self.write(image, "image")
        self.run_launcher(APPIMAGE=image)
        self.assertIn('Exec="%s"\n' % image, self.read(self.entry))
        self.assertFalse(os.path.exists(self.kept), "a hidden entry keeps no copy")

    def test_hidden_entry_written_again_as_it_changes(self):
        # one written for an AppImage that is gone, or with the icon by its name in the theme: written again
        self.write(self.entry, "[Desktop Entry]\nExec=\"/gone.AppImage\"\nIcon=rearmed-songbridge\nNoDisplay=true\n"
                               "X-Rearmed-Songbridge-Window-Icon=true\n")
        self.run_launcher()
        entry = self.read(self.entry)
        self.assertIn('Exec="%s"\n' % os.path.join(HERE, "rearmed-songbridge"), entry)
        self.assertIn("Icon=%s\n" % self.icon, entry)
        before = os.stat(self.entry).st_mtime_ns
        os.utime(self.entry, ns=(before - 10**9, before - 10**9))
        self.run_launcher()
        self.assertEqual(os.stat(self.entry).st_mtime_ns, before - 10**9, "the same text is not written again")

    def test_hidden_entry_without_the_mark_written_again(self):
        # as 0.4.0's test builds wrote it, with the icon by its name: written again with the path and the mark
        self.write(self.entry, "[Desktop Entry]\nType=Application\nName=Re-ARMed Song Bridge\nExec=\"/gone.AppImage\"\n"
                               "Icon=rearmed-songbridge\nTerminal=false\nNoDisplay=true\n"
                               "StartupWMClass=rearmed-songbridge\n")
        self.run_launcher()
        entry = self.read(self.entry)
        self.assertIn("Icon=%s\n" % self.icon, entry)
        self.assertIn("X-Rearmed-Songbridge-Window-Icon=true\n", entry)

    def test_icon_path_as_an_entry_string(self):
        # a backslash in the data folder's path is doubled in Icon=, as a desktop entry's strings have it
        data = os.path.join(self.root, "da\\ta")
        self.run_launcher(XDG_DATA_HOME=data)
        entry = self.read(os.path.join(data, "applications", "rearmed-songbridge.desktop"))
        self.assertIn("Icon=%s\n" % os.path.join(self.root, "da\\\\ta", "icons", "hicolor", "scalable", "apps",
                                                  "rearmed-songbridge.svg"), entry)

    def test_an_entry_there_is_left_alone(self):
        # the user's own, a hidden one too
        mine = "[Desktop Entry]\nName=mine\nIcon=rearmed-songbridge\nNoDisplay=true\n"
        self.write(self.entry, mine)
        self.write(self.icon, "<svg>old</svg>")
        self.run_launcher()
        self.assertEqual(self.read(self.entry), mine)
        self.assertEqual(self.read(self.icon), "<svg>old</svg>")

    def test_a_link_to_an_entry_that_is_gone_is_left_alone(self):
        os.makedirs(os.path.dirname(self.entry))
        os.symlink(os.path.join(self.root, "gone.desktop"), self.entry)
        self.run_launcher()
        self.assertTrue(os.path.islink(self.entry))
        self.assertEqual(os.readlink(self.entry), os.path.join(self.root, "gone.desktop"))

    def test_icon_brought_up_to_date(self):
        self.write(self.icon, "<svg>old</svg>")
        self.run_launcher()
        self.assertEqual(self.read(self.icon), self.read(os.path.join(HERE, "icon.svg")))

    def test_hidden_entry_does_not_replace_the_kept_copy(self):
        # a copy kept by --menu whose entry was taken out by hand: the next start's hidden entry is no menu's
        self.write(self.kept, "kept")
        self.write(self.entry, "[Desktop Entry]\nNoDisplay=true\nX-Rearmed-Songbridge-Window-Icon=true\n")
        image = os.path.join(self.root, "newer.AppImage")
        self.write(image, "newer")
        self.run_launcher(APPIMAGE=image)
        self.assertEqual(self.read(self.kept), "kept")

    def test_menu_replaces_the_hidden_entry(self):
        self.run_launcher()
        r = self.run_launcher("--menu")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("NoDisplay", self.read(self.entry))
        self.assertIn("Categories=Game;Settings;", self.read(self.entry))
        self.assertIn("Icon=%s\n" % os.path.join(HERE, "icon.svg"), self.read(self.entry))
        self.run_launcher()
        self.assertNotIn("NoDisplay", self.read(self.entry), "the menu's entry is not replaced by the hidden one")
        self.run_launcher("--no-menu")
        self.assertFalse(os.path.exists(self.entry))

    def test_menu_from_an_appimage_names_the_icon_by_its_path(self):
        image = os.path.join(self.root, "Re-ARMed_Song_Bridge-x86_64.AppImage")
        self.write(image, "image")
        r = self.run_launcher("--menu", APPIMAGE=image)
        self.assertEqual(r.returncode, 0, r.stderr)
        entry = self.read(self.entry)
        self.assertIn('Exec="%s"\n' % self.kept, entry)
        self.assertIn("Icon=%s\n" % self.icon, entry)
        self.assertEqual(self.read(self.icon), self.read(os.path.join(HERE, "icon.svg")))

    def test_failure_is_passed_over(self):
        # a data folder that can't be one (a file in its place): nothing written, and the app starts all the same
        self.write(os.path.join(self.root, "x"), "")
        r = self.run_launcher(XDG_DATA_HOME=os.path.join(self.root, "x"))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, "")
        self.assertIn("app.py", self.read(self.started))


if __name__ == "__main__":
    unittest.main()
