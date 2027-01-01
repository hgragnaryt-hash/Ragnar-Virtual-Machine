from __future__ import annotations
from pathlib import Path
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
    QSpinBox, QPushButton, QFileDialog, QFormLayout, QTabWidget, QWidget,
    QMessageBox, QCheckBox
)
from PySide6.QtCore import Qt

from rvm.config.constants import OS_PRESETS, OS_DEFAULTS, SUPPORTED_DISK_FORMATS, FIRMWARE_TYPES, NETWORK_MODES
from rvm.core.vm_instance import VMConfig
from rvm.utils.i18n import I18n


class CreateVMDialog(QDialog):
    def __init__(self, parent, i18n: I18n, default_machine_dir: str, default_disk_dir: str):
        super().__init__(parent)
        self.i18n = i18n
        self.setWindowTitle(i18n.t("create_vm"))
        self.setMinimumSize(620, 520)
        self._build_ui(default_machine_dir, default_disk_dir)
        self._apply_os_defaults(self.os_combo.currentText())

    def _build_ui(self, default_machine_dir: str, default_disk_dir: str):
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # General tab
        general = QWidget()
        form = QFormLayout(general)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Ex: Windows 10 Lab")
        self.os_combo = QComboBox()
        self.os_combo.addItems(OS_PRESETS)
        self.os_combo.currentTextChanged.connect(self._apply_os_defaults)

        self.iso_edit = QLineEdit()
        iso_row = QHBoxLayout()
        iso_row.addWidget(self.iso_edit)
        iso_btn = QPushButton(self.i18n.t("browse"))
        iso_btn.setObjectName("Secondary")
        iso_btn.clicked.connect(self._browse_iso)
        iso_row.addWidget(iso_btn)

        form.addRow(self.i18n.t("name"), self.name_edit)
        form.addRow(self.i18n.t("os"), self.os_combo)
        iso_wrap = QWidget(); iso_wrap.setLayout(iso_row)
        form.addRow(self.i18n.t("iso_image"), iso_wrap)
        self.tabs.addTab(general, self.i18n.t("general"))

        # Hardware tab
        hw = QWidget()
        hw_form = QFormLayout(hw)
        self.ram_spin = QSpinBox()
        self.ram_spin.setRange(256, 262144)
        self.ram_spin.setSingleStep(256)
        self.ram_spin.setSuffix(" MB")
        self.cpu_spin = QSpinBox()
        self.cpu_spin.setRange(1, 64)
        self.disk_spin = QSpinBox()
        self.disk_spin.setRange(1, 2048)
        self.disk_spin.setSuffix(" GB")
        self.disk_format = QComboBox()
        self.disk_format.addItems(SUPPORTED_DISK_FORMATS)
        self.firmware_combo = QComboBox()
        self.firmware_combo.addItems(FIRMWARE_TYPES)

        self.existing_disk_edit = QLineEdit()
        self.existing_disk_edit.setPlaceholderText("Opcional: usar disco existente")
        disk_row = QHBoxLayout()
        disk_row.addWidget(self.existing_disk_edit)
        disk_btn = QPushButton(self.i18n.t("browse"))
        disk_btn.setObjectName("Secondary")
        disk_btn.clicked.connect(self._browse_disk)
        disk_row.addWidget(disk_btn)
        disk_wrap = QWidget(); disk_wrap.setLayout(disk_row)

        hw_form.addRow(self.i18n.t("memory_mb"), self.ram_spin)
        hw_form.addRow(self.i18n.t("cores"), self.cpu_spin)
        hw_form.addRow(self.i18n.t("disk_size"), self.disk_spin)
        hw_form.addRow(self.i18n.t("disk_format"), self.disk_format)
        hw_form.addRow(self.i18n.t("firmware"), self.firmware_combo)
        hw_form.addRow(self.i18n.t("disk"), disk_wrap)
        self.tabs.addTab(hw, self.i18n.t("hardware"))

        # Network tab
        net = QWidget()
        net_form = QFormLayout(net)
        self.net_mode = QComboBox()
        # store internal values
        self.net_mode.addItem(self.i18n.t("nat"), "NAT")
        self.net_mode.addItem(self.i18n.t("bridge"), "Bridge")
        self.net_mode.addItem(self.i18n.t("host_only"), "Host-only")
        self.net_mode.addItem(self.i18n.t("none"), "None")
        self.adapter_combo = QComboBox()
        self.adapter_combo.addItems(["e1000", "virtio-net-pci", "rtl8139"])
        net_form.addRow(self.i18n.t("network_mode"), self.net_mode)
        net_form.addRow("Adaptador", self.adapter_combo)
        self.tabs.addTab(net, self.i18n.t("network"))

        # Advanced
        adv = QWidget()
        adv_form = QFormLayout(adv)
        self.accel_combo = QComboBox()
        self.accel_combo.addItem(self.i18n.t("auto"), "auto")
        self.accel_combo.addItem(self.i18n.t("whpx"), "whpx")
        self.accel_combo.addItem(self.i18n.t("tcg"), "tcg")
        self.boot_edit = QLineEdit("cdrom,hd")
        self.shared_folder_edit = QLineEdit()
        shared_row = QHBoxLayout()
        shared_row.addWidget(self.shared_folder_edit)
        shared_btn = QPushButton(self.i18n.t("browse"))
        shared_btn.setObjectName("Secondary")
        shared_btn.clicked.connect(self._browse_shared)
        shared_row.addWidget(shared_btn)
        shared_wrap = QWidget(); shared_wrap.setLayout(shared_row)

        self.usb_check = QCheckBox("Habilitar USB (tablet)")
        self.audio_check = QCheckBox("Habilitar áudio")
        self.audio_check.setChecked(True)
        self.clipboard_check = QCheckBox("Área de transferência compartilhada (GTK)")
        self.clipboard_check.setChecked(True)
        self.fullscreen_check = QCheckBox("Iniciar em tela cheia")
        adv_form.addRow(self.i18n.t("accel"), self.accel_combo)
        adv_form.addRow(self.i18n.t("boot_order"), self.boot_edit)
        adv_form.addRow(self.i18n.t("shared_folder"), shared_wrap)
        adv_form.addRow("", self.usb_check)
        adv_form.addRow("", self.audio_check)
        adv_form.addRow("", self.clipboard_check)
        adv_form.addRow("", self.fullscreen_check)
        note = QLabel(self.i18n.t("uefi_note"))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        adv_form.addRow("", note)
        self.tabs.addTab(adv, self.i18n.t("advanced"))

        # Buttons
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton(self.i18n.t("cancel"))
        cancel.setObjectName("Secondary")
        cancel.clicked.connect(self.reject)
        create = QPushButton(self.i18n.t("create"))
        create.clicked.connect(self._on_create)
        btns.addWidget(cancel)
        btns.addWidget(create)
        layout.addLayout(btns)

    def _apply_os_defaults(self, os_name: str):
        d = OS_DEFAULTS.get(os_name, OS_DEFAULTS["Outro"])
        self.ram_spin.setValue(int(d["ram"]))
        self.cpu_spin.setValue(int(d["cpus"]))
        self.disk_spin.setValue(int(d["disk"]))
        fw = d.get("firmware", "BIOS")
        idx = self.firmware_combo.findText(fw)
        if idx >= 0:
            self.firmware_combo.setCurrentIndex(idx)
        if not self.name_edit.text().strip():
            pass

    def _browse_iso(self):
        path, _ = QFileDialog.getOpenFileName(self, self.i18n.t("select_iso"), str(Path.home()), "ISO Images (*.iso);;All files (*.*)")
        if path:
            self.iso_edit.setText(path)

    def _browse_disk(self):
        path, _ = QFileDialog.getOpenFileName(self, self.i18n.t("select_disk"), str(Path.home()),
                                              "Disk Images (*.qcow2 *.vdi *.vhd *.vhdx *.raw *.img);;All files (*.*)")
        if path:
            self.existing_disk_edit.setText(path)
            # Infer format
            suf = Path(path).suffix.lower().lstrip('.')
            if suf == "img":
                suf = "raw"
            idx = self.disk_format.findText(suf)
            if idx >= 0:
                self.disk_format.setCurrentIndex(idx)

    def _browse_shared(self):
        path = QFileDialog.getExistingDirectory(self, self.i18n.t("select_folder"), str(Path.home()))
        if path:
            self.shared_folder_edit.setText(path)

    def _on_create(self):
        name = self.name_edit.text().strip()
        if not name:
            QMessageBox.warning(self, self.i18n.t("error"), "Informe um nome para a máquina virtual.")
            return
        self.accept()

    def get_config(self) -> VMConfig:
        cfg = VMConfig()
        cfg.name = self.name_edit.text().strip()
        cfg.os_type = self.os_combo.currentText()
        cfg.iso_path = self.iso_edit.text().strip()
        cfg.ram_mb = int(self.ram_spin.value())
        cfg.cpus = int(self.cpu_spin.value())
        cfg.disk_size_gb = int(self.disk_spin.value())
        cfg.disk_format = self.disk_format.currentText()
        cfg.firmware = self.firmware_combo.currentText()
        existing = self.existing_disk_edit.text().strip()
        cfg.disk_path = existing
        cfg.network_mode = self.net_mode.currentData() or "NAT"
        cfg.network_adapter = self.adapter_combo.currentText()
        cfg.accel = self.accel_combo.currentData() or "auto"
        cfg.boot_order = self.boot_edit.text().strip() or "cdrom,hd"
        cfg.shared_folder = self.shared_folder_edit.text().strip()
        cfg.usb_enabled = self.usb_check.isChecked()
        cfg.audio_enabled = self.audio_check.isChecked()
        cfg.clipboard_shared = self.clipboard_check.isChecked()
        cfg.fullscreen_on_start = self.fullscreen_check.isChecked()
        return cfg
