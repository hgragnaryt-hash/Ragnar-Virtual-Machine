from __future__ import annotations
import os
import subprocess
from pathlib import Path
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QFrame, QMessageBox,
    QInputDialog, QApplication, QStatusBar, QAbstractItemView, QGridLayout
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon

from rvm.config.settings import Settings
from rvm.core.vm_instance import VMInstance, VM_STATE_RUNNING, VM_STATE_PAUSED, VM_STATE_STOPPED
from rvm.core.vm_manager import VMManager
from rvm.core import qemu_engine
from rvm.core.snapshot_manager import create_snapshot
from rvm.utils.i18n import I18n
from rvm.utils.system_check import collect_system_info
from rvm.ui.styles import get_stylesheet
from rvm.ui.create_vm_dialog import CreateVMDialog
from rvm.ui.edit_vm_dialog import EditVMDialog
from rvm.ui.settings_dialog import SettingsDialog
from rvm.ui.vm_console import VMConsoleWindow
from rvm import __version__

STATE_COLORS = {
    "running": "#2ECC71",
    "paused": "#F39C12",
    "starting": "#3498DB",
    "stopped": "#95A5A6",
    "saving": "#9B59B6",
    "error": "#E74C3C",
}


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings, i18n: I18n, icon_path: str = ""):
        super().__init__()
        self.settings = settings
        self.i18n = i18n
        self.icon_path = icon_path
        self.manager = VMManager(settings)
        self.system_info = collect_system_info(settings.get("qemu_path", ""))
        self.consoles: dict[str, VMConsoleWindow] = {}

        self.setWindowTitle(f"{i18n.t('app_title')} {__version__}")
        self.resize(1160, 720)
        self.setMinimumSize(900, 580)
        if icon_path and Path(icon_path).exists():
            self.setWindowIcon(QIcon(icon_path))

        self._build_ui()
        self.apply_settings(settings.get("theme"), settings.get("language"))
        self._refresh_all()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_all)
        self.timer.start(1500)

        if not self.system_info.qemu_found:
            QTimer.singleShot(400, self._warn_qemu_missing)

    def _build_ui(self):
        root = QWidget(); root.setObjectName("Root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        # Sidebar
        sidebar = QWidget(); sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sv = QVBoxLayout(sidebar)
        brand = QLabel(self.i18n.t("app_title")); brand.setObjectName("Brand")
        brand.setWordWrap(True)
        sub = QLabel("RVM " + __version__); sub.setObjectName("BrandSub")
        sv.addSpacing(10); sv.addWidget(brand); sv.addWidget(sub); sv.addSpacing(20)

        self.nav_buttons = {}
        for key in ("home", "virtual_machines", "settings"):
            b = QPushButton(self.i18n.t(key))
            b.setObjectName("NavButton")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self._select_page(k))
            sv.addWidget(b)
            self.nav_buttons[key] = b
        sv.addStretch(1)
        self.lbl_side_qemu = QLabel()
        self.lbl_side_qemu.setObjectName("Muted")
        self.lbl_side_qemu.setWordWrap(True)
        sv.addWidget(self.lbl_side_qemu)
        sv.addSpacing(12)
        h.addWidget(sidebar)

        # Content
        self.content = QWidget()
        cv = QVBoxLayout(self.content)
        cv.setContentsMargins(24, 20, 24, 20)
        cv.setSpacing(14)

        # Home page
        self.home_page = QWidget()
        hv = QVBoxLayout(self.home_page)
        hv.setContentsMargins(0, 0, 0, 0)
        title = QLabel(self.i18n.t("welcome")); title.setObjectName("H1")
        desc = QLabel(self.i18n.t("welcome_sub")); desc.setObjectName("Muted")
        hv.addWidget(title); hv.addWidget(desc); hv.addSpacing(10)

        cards = QGridLayout()
        self.card_vms = self._make_card(self.i18n.t("virtual_machines"), "0")
        self.card_running = self._make_card(self.i18n.t("running"), "0")
        self.card_ram = self._make_card(self.i18n.t("ram"), "0 MB")
        self.card_disk = self._make_card(self.i18n.t("storage"), "0 GB")
        for i, c in enumerate((self.card_vms[0], self.card_running[0], self.card_ram[0], self.card_disk[0])):
            cards.addWidget(c, 0, i)
        hv.addLayout(cards)

        sys_frame = QFrame(); sys_frame.setObjectName("Card")
        sl = QVBoxLayout(sys_frame)
        st = QLabel(self.i18n.t("system_info")); st.setObjectName("CardTitle")
        sl.addWidget(st)
        self.lbl_sys_info_home = QLabel()
        self.lbl_sys_info_home.setWordWrap(True)
        self.lbl_sys_info_home.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sl.addWidget(self.lbl_sys_info_home)
        hv.addWidget(sys_frame)
        hv.addStretch(1)

        # VM list page
        self.vms_page = QWidget()
        vv = QVBoxLayout(self.vms_page)
        vv.setContentsMargins(0, 0, 0, 0)
        hrow = QHBoxLayout()
        htitle = QLabel(self.i18n.t("virtual_machines")); htitle.setObjectName("H1")
        hrow.addWidget(htitle); hrow.addStretch(1)
        self.btn_create = QPushButton("+ " + self.i18n.t("create_vm"))
        self.btn_create.clicked.connect(self._create_vm)
        hrow.addWidget(self.btn_create)
        vv.addLayout(hrow)

        toolbar = QHBoxLayout()
        self.btn_start = QPushButton(self.i18n.t("start")); self.btn_start.clicked.connect(self._start_vm)
        self.btn_shutdown = QPushButton(self.i18n.t("shutdown")); self.btn_shutdown.setObjectName("Secondary")
        self.btn_shutdown.clicked.connect(self._shutdown_vm)
        self.btn_restart = QPushButton(self.i18n.t("restart")); self.btn_restart.setObjectName("Secondary")
        self.btn_restart.clicked.connect(lambda: self._safe_qmp(qemu_engine.reset_vm))
        self.btn_pause = QPushButton(self.i18n.t("pause")); self.btn_pause.setObjectName("Secondary")
        self.btn_pause.clicked.connect(self._toggle_pause)
        self.btn_configure = QPushButton(self.i18n.t("configure")); self.btn_configure.setObjectName("Secondary")
        self.btn_configure.clicked.connect(self._configure_vm)
        self.btn_console = QPushButton(self.i18n.t("open_console")); self.btn_console.setObjectName("Secondary")
        self.btn_console.clicked.connect(self._open_console)
        self.btn_clone = QPushButton(self.i18n.t("clone")); self.btn_clone.setObjectName("Secondary")
        self.btn_clone.clicked.connect(self._clone_vm)
        self.btn_delete = QPushButton(self.i18n.t("delete")); self.btn_delete.setObjectName("Danger")
        self.btn_delete.clicked.connect(self._delete_vm)
        for b in (self.btn_start, self.btn_shutdown, self.btn_restart, self.btn_pause,
                  self.btn_console, self.btn_configure, self.btn_clone, self.btn_delete):
            toolbar.addWidget(b)
        toolbar.addStretch(1)
        vv.addLayout(toolbar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([
            self.i18n.t("name"), self.i18n.t("os"), self.i18n.t("status"),
            self.i18n.t("ram"), self.i18n.t("cpu"), self.i18n.t("disk")
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for i in range(1, 6):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.doubleClicked.connect(lambda: self._open_console())
        vv.addWidget(self.table, 1)
        self.table.cellClicked.connect(self._sync_buttons)

        # Settings quick page (embedded panel with button to full dialog)
        self.settings_page = QWidget()
        sv2 = QVBoxLayout(self.settings_page)
        sv2.setContentsMargins(0, 0, 0, 0)
        st2 = QLabel(self.i18n.t("settings")); st2.setObjectName("H1")
        sv2.addWidget(st2)
        quick = QFrame(); quick.setObjectName("Card")
        ql = QVBoxLayout(quick)
        qbtn = QPushButton(self.i18n.t("settings"))
        qbtn.clicked.connect(self._open_settings_dialog)
        qbtn.setFixedWidth(220)
        ql.addWidget(qbtn)
        self.lbl_sys_info_settings = QLabel()
        self.lbl_sys_info_settings.setWordWrap(True)
        self.lbl_sys_info_settings.setTextInteractionFlags(Qt.TextSelectableByMouse)
        ql.addWidget(self.lbl_sys_info_settings)
        sv2.addWidget(quick)
        sv2.addStretch(1)

        self.pages = {"home": self.home_page, "virtual_machines": self.vms_page, "settings": self.settings_page}
        for p in self.pages.values():
            cv.addWidget(p)
        h.addWidget(self.content, 1)
        self.setCentralWidget(root)

        sb = QStatusBar()
        self.setStatusBar(sb)
        self.lbl_status = QLabel()
        sb.addWidget(self.lbl_status)
        self._select_page("home")

    def _make_card(self, title: str, value: str):
        frame = QFrame(); frame.setObjectName("Card")
        v = QVBoxLayout(frame)
        t = QLabel(title); t.setObjectName("Muted")
        val = QLabel(value); val.setObjectName("H1")
        v.addWidget(t); v.addWidget(val)
        return frame, val

    def apply_settings(self, theme: str, language: str):
        self.i18n.set_lang(language)
        self.setStyleSheet(get_stylesheet(theme))
        # Update static labels
        for key, b in self.nav_buttons.items():
            b.setText(self.i18n.t(key))
        self._rebuild_texts()
        self._select_page(getattr(self, "_current_page", "home"))
        self._refresh_all()

    def _rebuild_texts(self):
        # Rebuild the whole central UI to refresh all translations cleanly
        old = self.centralWidget()
        self._build_ui()
        if old:
            old.deleteLater()
        self._select_page("home")

    def _select_page(self, key: str):
        self._current_page = key
        for k, p in self.pages.items():
            p.setVisible(k == key)
        for k, b in self.nav_buttons.items():
            b.setProperty("active", "true" if k == key else "false")
            b.style().unpolish(b); b.style().polish(b)
        if key == "virtual_machines":
            self._refresh_table()

    def _warn_qemu_missing(self):
        QMessageBox.warning(
            self, self.i18n.t("qemu_status"),
            self.i18n.t("qemu_missing_warn") + "\n\nQEMU: https://www.qemu.org/download/#windows"
        )

    def _refresh_all(self):
        vms = self.manager.list_vms()
        n_running = sum(1 for v in vms if v.state == VM_STATE_RUNNING)
        mem_used = sum(int(v.config.ram_mb) for v in vms if v.is_running())
        disk_total = 0.0
        for v in vms:
            p = v.config.disk_path
            if p and Path(p).exists():
                try:
                    disk_total += Path(p).stat().st_size / (1024 ** 3)
                except Exception:
                    pass
        self.card_vms[1].setText(str(len(vms)))
        self.card_running[1].setText(str(n_running))
        self.card_ram[1].setText(f"{mem_used} MB")
        self.card_disk[1].setText(f"{disk_total:.2f} GB")

        info = self.system_info
        vtext = self.i18n.t("enabled") if info.virtualization_enabled else self.i18n.t("disabled")
        qtext = self.i18n.t("qemu_found") if info.qemu_found else self.i18n.t("qemu_missing")
        sys_text = (
            f"{info.os_name} {info.os_version} ({info.arch})\n"
            f"CPU: {info.cpu_name} ({info.cpu_cores} núcleos)\n"
            f"RAM: {info.ram_total_gb} GB | {self.i18n.t('virtualization')}: {vtext}\n"
            f"QEMU: {qtext} {info.qemu_path}"
        )
        self.lbl_sys_info_home.setText(sys_text)
        self.lbl_sys_info_settings.setText(sys_text)
        self.lbl_side_qemu.setText(f"QEMU: {qtext}")
        self.lbl_status.setText(
            f"VMs: {len(vms)} | {self.i18n.t('running')}: {n_running} | "
            f"{self.i18n.t('ram')}: {mem_used} MB | {self.i18n.t('storage')}: {disk_total:.2f} GB"
        )
        if self._current_page == "virtual_machines":
            self._refresh_table()

    def _refresh_table(self):
        vms = self.manager.list_vms()
        self.table.setRowCount(len(vms))
        for row, vm in enumerate(vms):
            self.table.setItem(row, 0, QTableWidgetItem(vm.name))
            self.table.setItem(row, 1, QTableWidgetItem(vm.config.os_type))
            state_item = QTableWidgetItem(self.i18n.t(vm.state) if vm.state in ("running", "stopped", "paused", "starting", "saving") else (vm.last_error or self.i18n.t("error_state")))
            state_item.setForeground(Qt.GlobalColor.white if vm.state == "running" else Qt.GlobalColor.gray)
            self.table.setItem(row, 2, state_item)
            self.table.setItem(row, 3, QTableWidgetItem(f"{vm.config.ram_mb} MB"))
            self.table.setItem(row, 4, QTableWidgetItem(str(vm.config.cpus)))
            size = vm.config.disk_size_gb
            actual = ""
            if vm.config.disk_path and Path(vm.config.disk_path).exists():
                actual = f" ({Path(vm.config.disk_path).stat().st_size/(1024**3):.1f}G)"
            self.table.setItem(row, 5, QTableWidgetItem(f"{size} GB {vm.config.disk_format}{actual}"))
        if vms and self.table.currentRow() < 0:
            self.table.selectRow(0)
        self._sync_buttons()

    def _selected_vm(self):
        row = self.table.currentRow()
        vms = self.manager.list_vms()
        if 0 <= row < len(vms):
            return vms[row]
        return None

    def _sync_buttons(self):
        vm = self._selected_vm()
        running = bool(vm and vm.is_running())
        any_sel = vm is not None
        for b in (self.btn_shutdown, self.btn_restart, self.btn_pause, self.btn_console):
            b.setEnabled(running)
        self.btn_pause.setText(self.i18n.t("resume") if (vm and vm.state == "paused") else self.i18n.t("pause"))
        self.btn_start.setEnabled(any_sel and vm.state == "stopped")
        self.btn_configure.setEnabled(any_sel and not running)
        self.btn_clone.setEnabled(any_sel and not running)
        self.btn_delete.setEnabled(any_sel and not running)

    def _require_qemu(self) -> bool:
        if not self.system_info.qemu_found:
            QMessageBox.critical(self, self.i18n.t("error"), self.i18n.t("qemu_missing_warn"))
            return False
        return True

    def _create_vm(self):
        dlg = CreateVMDialog(self, self.i18n,
                             self.settings.get("machines_dir", ""),
                             self.settings.get("disks_dir", ""))
        if dlg.exec():
            cfg = dlg.get_config()
            try:
                self.manager.create_vm(cfg, create_disk=not bool(cfg.disk_path))
                QMessageBox.information(self, self.i18n.t("success"), self.i18n.t("vm_created"))
                self._refresh_all()
            except Exception as e:
                QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _start_vm(self):
        vm = self._selected_vm()
        if not vm: return
        if not self._require_qemu(): return
        try:
            if self.settings.get("auto_snapshot_before_start") and vm.config.disk_path and Path(vm.config.disk_path).exists():
                qemu_img = self.manager._guess_qemu_img()
                if qemu_img:
                    from datetime import datetime
                    create_snapshot(qemu_img, Path(vm.config.disk_path), "auto_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
            use_whpx = bool(self.settings.get("enable_whpx")) and bool(self.system_info.whpx_available)
            qemu_engine.start_vm(vm, self.system_info.qemu_path,
                                 enable_whpx=use_whpx,
                                 log_dir=Path(self.settings.get("log_dir")))
            self._select_page("virtual_machines")
            self._open_console()
        except Exception as e:
            vm.last_error = str(e)
            vm.set_state("error")
            QMessageBox.critical(self, self.i18n.t("error"), str(e))
        self._refresh_all()

    def _shutdown_vm(self):
        vm = self._selected_vm()
        if not vm: return
        try:
            qemu_engine.shutdown_vm(vm, force=False)
        except Exception as e:
            QMessageBox.critical(self, self.i18n.t("error"), str(e))
        self._refresh_all()

    def _toggle_pause(self):
        vm = self._selected_vm()
        if not vm: return
        self._safe_qmp(qemu_engine.resume_vm if vm.state == "paused" else qemu_engine.pause_vm)

    def _safe_qmp(self, fn):
        vm = self._selected_vm()
        if not vm: return
        try:
            fn(vm)
        except Exception as e:
            QMessageBox.critical(self, self.i18n.t("error"), str(e))
        self._refresh_all()

    def _open_console(self):
        vm = self._selected_vm()
        if not vm: return
        if vm.id not in self.consoles or not self.consoles[vm.id].isVisible():
            w = VMConsoleWindow(vm, self.i18n, self)
            self.consoles[vm.id] = w
        w = self.consoles[vm.id]
        w.show(); w.raise_(); w.activateWindow()

    def _configure_vm(self):
        vm = self._selected_vm()
        if not vm: return
        qemu_img = self.manager._guess_qemu_img()
        dlg = EditVMDialog(self, vm, self.i18n, qemu_img)
        if dlg.exec():
            try:
                self.manager.update_vm(vm)
                self._refresh_all()
            except Exception as e:
                QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _clone_vm(self):
        vm = self._selected_vm()
        if not vm: return
        name, ok = QInputDialog.getText(self, self.i18n.t("clone"), self.i18n.t("name"), text=f"{vm.name} (cópia)")
        if ok and name.strip():
            try:
                self.manager.clone_vm(vm.id, name.strip())
                QMessageBox.information(self, self.i18n.t("success"), self.i18n.t("vm_cloned"))
                self._refresh_all()
            except Exception as e:
                QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _delete_vm(self):
        vm = self._selected_vm()
        if not vm: return
        msg = self.i18n.t("confirm_delete_msg", name=vm.name)
        reply = QMessageBox.question(self, self.i18n.t("confirm_delete"), msg,
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply != QMessageBox.Yes:
            return
        del_disk = False
        if vm.config.disk_path and Path(vm.config.disk_path).exists():
            if self.settings.get("confirm_delete_disk", True):
                del_disk = QMessageBox.question(
                    self, self.i18n.t("confirm_delete"),
                    self.i18n.t("delete_disk_too") + f"\n{vm.config.disk_path}",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No
                ) == QMessageBox.Yes
        try:
            self.manager.delete_vm(vm.id, delete_disk=del_disk)
            QMessageBox.information(self, self.i18n.t("success"), self.i18n.t("vm_deleted"))
            self._refresh_all()
        except Exception as e:
            QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _open_settings_dialog(self):
        dlg = SettingsDialog(self, self.settings, self.i18n)
        if dlg.exec():
            self.system_info = collect_system_info(self.settings.get("qemu_path", ""))
            self.apply_settings(self.settings.get("theme"), self.settings.get("language"))

    def closeEvent(self, event):
        running = [v for v in self.manager.vms.values() if v.is_running()]
        if running:
            reply = QMessageBox.question(
                self, self.i18n.t("confirm_delete"),
                "Existem máquinas virtuais em execução. Desligá-las antes de sair?",
                QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel, QMessageBox.Cancel
            )
            if reply == QMessageBox.Cancel:
                event.ignore()
                return
            if reply == QMessageBox.Yes:
                for v in running:
                    try:
                        qemu_engine.shutdown_vm(v, force=False)
                    except Exception:
                        pass
        super().closeEvent(event)
