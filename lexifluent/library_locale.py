"""Apply the interface locale to Qt's native controls at startup and on Settings save.

Example: `install(app, "fr")` also translates Save/Cancel and calendar navigation.
"""

from PySide6 import QtCore

from lexifluent import i18n


def install(app: QtCore.QCoreApplication, code: str) -> None:
    """Keep the Qt translator alive for the event loop; e.g. a French file dialog uses French buttons."""

    i18n.configure(code)
    QtCore.QLocale.setDefault(QtCore.QLocale(i18n.language()))
    previous = app.findChild(QtCore.QTranslator, "uiQtTranslator")
    if previous is not None:
        app.removeTranslator(previous)
        # Another switch can precede deferred deletion, e.g. switching back to English.
        previous.setObjectName("")
        previous.deleteLater()
    translator = QtCore.QTranslator(app)
    translator.setObjectName("uiQtTranslator")
    directory = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load(f"qtbase_{i18n.language()}", directory):
        app.installTranslator(translator)

def switch(app, code: str) -> None:
    """Update live Qt controls in place, e.g. keep a partially completed round."""

    from PySide6 import QtGui, QtWidgets

    changes = i18n.caption_changes(code)
    install(app, code)
    hooks = []
    for root in app.topLevelWidgets():
        for action in root.findChildren(QtGui.QAction):
            if new := changes.get(action.text()):
                action.setText(new)
        for widget in [root, *root.findChildren(QtWidgets.QWidget)]:
            if hook := getattr(widget, "retranslate_ui", None):
                hooks.append(hook)
            props = ["toolTip", "accessibleName", "statusTip", "whatsThis"]
            if isinstance(widget, (QtWidgets.QLabel, QtWidgets.QAbstractButton)):
                if widget.objectName() not in {"practiceChoice", "practicePrompt", "practiceResult", "practiceDetails"}:
                    props.append("text")
            elif isinstance(widget, QtWidgets.QGroupBox):
                props.append("title")
            elif isinstance(widget, (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)):
                props.append("placeholderText")
            elif isinstance(widget, QtWidgets.QTabBar):
                for idx in range(widget.count()):
                    if new := changes.get(widget.tabText(idx)):
                        widget.setTabText(idx, new)
            elif isinstance(widget, QtWidgets.QComboBox) and not widget.isEditable() and widget.objectName() != "uiLanguage":
                with QtCore.QSignalBlocker(widget):
                    for idx in range(widget.count()):
                        if new := changes.get(widget.itemText(idx)):
                            widget.setItemText(idx, new)
            if widget.isWindow():
                props.append("windowTitle")
            for prop in props:
                old = widget.property(prop)
                if old and (new := changes.get(old)) and new != old:
                    widget.setProperty(prop, new)
    for hook in hooks:
        hook()
