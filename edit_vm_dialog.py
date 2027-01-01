from __future__ import annotations
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QSpinBox, QPushButton, QFileDialog, QFormLayout, QTabWidget, QWidget,
    QMessageBox, QCheckBox, QListWidget, QInputDialog
)
from PySide6.QtCore import Qt

from rvm.config.constants import OS_PRESETS, SUPPORTED_DISK_FORMATS, FIRMWARE_TYPES
from rvm.core.vm_instance import VMInstance
from rvm.core import snapshot_manager
from rvm.utils.i18n import I18n
from rvm.utils.logger import get_logger

log = get_logger("rvm.ui.edit")


class EditVMDialog(QDialog):
    def __init__(self, parent, vm: VMInstance, i18n: I18n, qemu_img_path: str):
        super().__init__(parent)
        self.vm = vm
        self.i18n = i18n
        self.qemu_img_path = qemu_img_path
        self.setWindowTitle(f"{i18n.t('configure')} - {vm.name}")
        self.setMinimumSize(640, 560)
        self._build_ui()
        self._load_snapshots()

    def _build_ui(self):
        cfg = self.vm.config
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # General
        g = QWidget()
        gf = QFormLayout(g)
        self.name_edit = QLineEdit(cfg.name)
        self.os_combo = QComboBox(); self.os_combo.addItems(OS_PRESETS)
        idx = self.os_combo.findText(cfg.os_type)
        if idx >= 0: self.os_combo.setCurrentIndex(idx)
        self.iso_edit = QLineEdit(cfg.iso_path)
        iso_row = QHBoxLayout(); iso_row.addWidget(self.iso_edit)
        iso_btn = QPushButton(self.i18n.t("browse")); iso_btn.setObjectName("Secondary")
        iso_btn.clicked.connect(lambda: self._pick_file(self.iso_edit, "ISO (*.iso);;All (*.*)"))
        iso_row.addWidget(iso_btn)
        iso_w = QWidget(); iso_w.setLayout(iso_row)
        gf.addRow(self.i18n.t("name"), self.name_edit)
        gf.addRow(self.i18n.t("os"), self.os_combo)
        gf.addRow(self.i18n.t("iso_image"), iso_w)
        tabs.addTab(g, self.i18n.t("general"))

        # Hardware
        h = QWidget()
        hf = QFormLayout(h)
        self.ram_spin = QSpinBox(); self.ram_spin.setRange(128, 262144); self.ram_spin.setValue(int(cfg.ram_mb))
        self.cpu_spin = QSpinBox(); self.cpu_spin.setRange(1, 64); self.cpu_spin.setValue(int(cfg.cpus))
        self.firmware_combo = QComboBox(); self.firmware_combo.addItems(FIRMWARE_TYPES)
        idx = self.firmware_combo.findText(cfg.firmware)
        if idx >= 0: self.firmware_combo.setCurrentIndex(idx)
        self.disk_edit = QLineEdit(cfg.disk_path)
        self.fmt_combo = QComboBox(); self.fmt_combo.addItems(SUPPORTED_DISK_FORMATS)
        idx = self.fmt_combo.findText(cfg.disk_format)
        if idx >= 0: self.fmt_combo.setCurrentIndex(idx)
        disk_row = QHBoxLayout(); disk_row.addWidget(self.disk_edit)
        disk_btn = QPushButton(self.i18n.t("browse")); disk_btn.setObjectName("Secondary")
        disk_btn.clicked.connect(lambda: self._pick_file(self.disk_edit, "Disk (*.qcow2 *.vdi *.vhd *.vhdx *.raw *.img);;All (*.*)"))
        disk_row.addWidget(disk_btn)
        disk_w = QWidget(); disk_w.setLayout(disk_row)
        hf.addRow(self.i18n.t("memory_mb"), self.ram_spin)
        hf.addRow(self.i18n.t("cores"), self.cpu_spin)
        hf.addRow(self.i18n.t("firmware"), self.firmware_combo)
        hf.addRow(self.i18n.t("disk"), disk_w)
        hf.addRow(self.i18n.t("disk_format"), self.fmt_combo)
        self.audio_check = QCheckBox("Áudio"); self.audio_check.setChecked(bool(cfg.audio_enabled))
        self.usb_check = QCheckBox("USB (tablet)"); self.usb_check.setChecked(bool(cfg.usb_enabled))
        self.clipboard_check = QCheckBox("Área de transferência compartilhada (GTK)"); self.clipboard_check.setChecked(bool(cfg.clipboard_shared))
        self.fullscreen_check = QCheckBox("Iniciar em tela cheia"); self.fullscreen_check.setChecked(bool(cfg.fullscreen_on_start))
        hf.addRow("", self.audio_check)
        hf.addRow("", self.usb_check)
        hf.addRow("", self.clipboard_check)
        hf.addRow("", self.fullscreen_check)
        tabs.addTab(h, self.i18n.t("hardware"))

        # Network / advanced
        n = QWidget()
        nf = QFormLayout(n)
        self.net_combo = QComboBox()
        for label, val in [(self.i18n.t("nat"), "NAT"), (self.i18n.t("bridge"), "Bridge"),
                           (self.i18n.t("host_only"), "Host-only"), (self.i18n.t("none"), "None")]:
            self.net_combo.addItem(label, val)
        idx = self.net_combo.findData(cfg.network_mode)
        if idx >= 0: self.net_combo.setCurrentIndex(idx)
        self.adapter_combo = QComboBox(); self.adapter_combo.addItems(["e1000", "virtio-net-pci", "rtl8139"])
        idx = self.adapter_combo.findText(cfg.network_adapter)
        if idx >= 0: self.adapter_combo.setCurrentIndex(idx)
        self.shared_edit = QLineEdit(cfg.shared_folder)
        shared_row = QHBoxLayout(); shared_row.addWidget(self.shared_edit)
        sh_btn = QPushButton(self.i18n.t("browse")); sh_btn.setObjectName("Secondary")
        sh_btn.clicked.connect(lambda: self._pick_dir(self.shared_edit))
        shared_row.addWidget(sh_btn)
        sh_w = QWidget(); sh_w.setLayout(shared_row)
        self.accel_combo = QComboBox()
        for label, val in [(self.i18n.t("auto"), "auto"), (self.i18n.t("whpx"), "whpx"), (self.i18n.t("tcg"), "tcg")]:
            self.accel_combo.addItem(label, val)
        idx = self.accel_combo.findData(cfg.accel)
        if idx >= 0: self.accel_combo.setCurrentIndex(idx)
        nf.addRow(self.i18n.t("network_mode"), self.net_combo)
        nf.addRow("Adaptador", self.adapter_combo)
        nf.addRow(self.i18n.t("shared_folder"), sh_w)
        nf.addRow(self.i18n.t("accel"), self.accel_combo)
        tabs.addTab(n, self.i18n.t("network"))

        # Snapshots
        s = QWidget()
        sv = QVBoxLayout(s)
        self.snap_list = QListWidget()
        sv.addWidget(self.snap_list)
        row = QHBoxLayout()
        take = QPushButton(self.i18n.t("take_snapshot"))
        delete = QPushButton(self.i18n.t("delete_snapshot")); delete.setObjectName("Danger")
        restore = QPushButton(self.i18n.t("restore_snapshot")); restore.setObjectName("Secondary")
        row.addWidget(take); row.addWidget(restore); row.addWidget(delete); row.addStretch(1)
        sv.addLayout(row)
        take.clicked.connect(self._take_snapshot)
        delete.clicked.connect(self._delete_snapshot)
        restore.clicked.connect(self._restore_snapshot)
        tabs.addTab(s, self.i18n.t("snapshots"))

        # Buttons
        btns = QHBoxLayout(); btns.addStretch(1)
        cancel = QPushButton(self.i18n.t("cancel")); cancel.setObjectName("Secondary")
        cancel.clicked.connect(self.reject)
        save = QPushButton(self.i18n.t("save")); save.clicked.connect(self._on_save)
        btns.addWidget(cancel); btns.addWidget(save)
        layout.addLayout(btns)

    def _pick_file(self, edit: QLineEdit, filt: str):
        p, _ = QFileDialog.getOpenFileName(self, self.i18n.t("select_disk"), str(Path.home()), filt)
        if p: edit.setText(p)

    def _pick_dir(self, edit: QLineEdit):
        p = QFileDialog.getExistingDirectory(self, self.i18n.t("select_folder"), str(Path.home()))
        if p: edit.setText(p)

    def _disk_path(self) -> Path | None:
        p = self.vm.config.disk_path or self.disk_edit.text().strip()
        return Path(p) if p else None

    def _load_snapshots(self):
        self.snap_list.clear()
        disk = self._disk_path()
        if not disk or not disk.exists():
            return
        try:
            snaps = snapshot_manager.list_snapshots(self.qemu_img_path, disk)
            for s in snaps:
                self.snap_list.addItem(f"{s.name}  ({s.date})")
        except Exception as e:
            self.snap_list.addItem(f"Erro: {e}")

    def _take_snapshot(self):
        if self.vm.is_running():
            QMessageBox.warning(self, self.i18n.t("warning"), "Desligue a VM para criar snapshots de disco.")
            return
        disk = self._disk_path()
        if not disk:
            QMessageBox.warning(self, self.i18n.t("error"), "A VM não possui disco virtual.")
            return
        name, ok = QInputDialog.getText(self, self.i18n.t("new_snapshot"), self.i18n.t("snapshot_name"))
        if ok and name.strip():
            try:
                snapshot_manager.create_snapshot(self.qemu_img_path, disk, name.strip())
                self._load_snapshots()
            except Exception as e:
                QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _delete_snapshot(self):
        item = self.snap_list.currentItem()
        if not item: return
        name = item.text().split("  (")[0]
        disk = self._disk_path()
        if not disk: return
        if QMessageBox.question(self, self.i18n.t("confirm_delete"), f"Excluir snapshot '{name}'?") == QMessageBox.Yes:
            try:
                snapshot_manager.delete_snapshot(self.qemu_img_path, disk, name)
                self._load_snapshots()
            except Exception as e:
                QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _restore_snapshot(self):
        item = self.snap_list.currentItem()
        if not item: return
        name = item.text().split("  (")[0]
        disk = self._disk_path()
        if not disk: return
        if QMessageBox.question(self, self.i18n.t("confirm_delete"), f"Restaurar disco para o snapshot '{name}'?") == QMessageBox.Yes:
            try:
                snapshot_manager.apply_snapshot(self.qemu_img_path, disk, name)
                QMessageBox.information(self, self.i18n.t("success"), "Snapshot restaurado.")
            except Exception as e:
                QMessageBox.critical(self, self.i18n.t("error"), str(e))

    def _on_save(self):
        cfg = self.vm.config
        cfg.name = self.name_edit.text().strip() or cfg.name
        cfg.os_type = self.os_combo.currentText()
        cfg.iso_path = self.iso_edit.text().strip()
        cfg.ram_mb = int(self.ram_spin.value())
        cfg.cpus = int(self.cpu_spin.value())
        cfg.firmware = self.firmware_combo.currentText()
        cfg.disk_path = self.disk_edit.text().strip()
        cfg.disk_format = self.fmt_combo.currentText()
        cfg.network_mode = self.net_combo.currentData() or "NAT"
        cfg.network_adapter = self.adapter_combo.currentText()
        cfg.shared_folder = self.shared_edit.text().strip()
        cfg.accel = self.accel_combo.currentData() or "auto"
        cfg.audio_enabled = self.audio_check.isChecked()
        cfg.usb_enabled = self.usb_check.isChecked()
        cfg.clipboard_shared = self.clipboard_check.isChecked()
        cfg.fullscreen_on_start = self.fullscreen_check.isChecked()
        self.accept()
