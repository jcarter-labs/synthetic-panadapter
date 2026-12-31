# Install

You need Windows 11 and Python 3.13 from [python.org](https://www.python.org/downloads/), which
includes Tkinter.

## 1. Install pipx

pipx puts the app's command on your PATH, so it runs from any folder. In PowerShell:

```
py -3.13 -m pip install --user pipx
py -3.13 -m pipx ensurepath
```

Open a new terminal afterwards.

## 2. Install the app

```
git clone https://github.com/jcarter-labs/synthetic-panadapter
cd synthetic-panadapter
pipx install -e . --python 3.13
```

Without Git, use the green **Code** button on the GitHub page, choose **Download ZIP** and unzip it.
Then `cd` into the unzipped folder that contains `pyproject.toml`, and run only the `pipx` line.

Keep the folder: the app runs from it.

## 3. Start it

```
synthetic-panadapter
```

On first start it asks for your callsign. See [How to use it](usage.md).

## Desktop icon

From the app's folder:

```
powershell -ExecutionPolicy Bypass -File scripts\create_shortcut.ps1
```

Double-click **Synthetic Panadapter** on the desktop to start the app without a console window.

## Update

In the app's folder, run `git pull`, then restart the app.

## Move the folder

Repeat the `pipx install` command in the new place with `--force` added. If you use the desktop
icon, run its script again.
