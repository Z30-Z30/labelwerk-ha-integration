# Labelwerk for Home Assistant

An integration that prints labels on Brother QL printers from automations, scripts and dashboards, through a
[Labelwerk](https://github.com/Z30-Z30/labelwerk) server.

**This is not Labelwerk itself.** You need a running Labelwerk 0.4.0 or newer: as a
[Home Assistant app](https://github.com/Z30-Z30/labelwerk-ha-app), with Docker or on Unraid. The integration adds
what the app cannot: actions and entities.

## Installation

Needs Home Assistant 2026.12 or newer.

1. Open the **Marketplace** in Home Assistant and choose **Add via link**.
2. Enter `https://github.com/Z30-Z30/labelwerk-ha-integration`, add it and install it.
3. Go to **Settings → Devices & services → Add integration** and choose **Labelwerk**. If it is not in the list,
   restart Home Assistant first.
4. Enter the address of your server, for example `http://192.168.1.20:8080`, and the API token if you have set one.

**With the Labelwerk app**, set an **API token** on the app's **Configuration** tab and restart the app. The address
is `http://<hostname>:8080`; the hostname is on the app's **Info** tab and looks like `a1b2c3d4-labelwerk`. If the app
passes its print jobs on to another server, enter the address of that server instead.

## Printing

```yaml
action: labelwerk.print_label
data:
  title: Plum jam
  text: "{{ now().strftime('%-d %b %Y') }}"
  qr: https://example.com/recipes/plum-jam
```

A label needs at least one of `title`, `text`, `qr`, `barcode` and `image`. Labelwerk picks font size and length so
that everything fits the roll in the printer. All fields are in the action's form under **Developer tools → Actions**;
[the API documentation](https://github.com/Z30-Z30/labelwerk/blob/main/docs/api.md) describes them in detail.

- With several printers, choose one with `device_id`.
- A network printer cannot be asked what it is: give `roll` and `model` as well.
- With `response_variable` you get the answer of the server, for example whether the printer confirmed the label.

`labelwerk.preview_label` takes the same fields (without `copies`), prints nothing and shows the label in the image
entity **Label preview**.

## Entities

| Entity | What it says |
|---|---|
| Problem (per printer) | On when the printer cannot print. The attribute `problems` says why: cover open, no roll, … |
| Roll (per USB printer) | The roll in the printer, with its size as attributes |
| Label preview | The label drawn last by `labelwerk.preview_label` |

The state is read every five minutes and after each print job. A printer that is switched off is unavailable.

If your printer no longer switches itself off since you use the integration, turn off **Enable polling for changes** in
the integration's system options. Printing works without it.

## Not affiliated

Not affiliated with Brother Industries.
