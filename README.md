# Andromeda, with changes

Andromeda runs Android apps on [FuriOS](https://furilabs.com), the Linux system on FuriLabs phones. This is a fork of [FuriLabs/andromeda](https://github.com/FuriLabs/andromeda) with my own changes, on the `better-andromeda` branch. It's made and tested on a Furi FLX1s, isn't an official FuriLabs version, and some of it is still experimental.

## What's different from FuriLabs' version

- **Apps open even when Android is off.** Tap an Android app and Android starts by itself, with a window showing the app's name and icon while you wait. It asks first, in case the tap was a slip, until you tick "Don't ask again" (`gsettings set io.github.neathwel.andromeda ask-before-start true` brings the question back). You can tap several apps, and they open in order. Before, this opened Settings and forgot which app you wanted.
- **A Back button under Android apps.** Only Back, in the centre. FuriLabs' image hides Android's navigation bar, so there was no Back on the screen.
- **Installing an APK asks first.** A window shows the app's name, version and size, starts Android if needed, and tells you whether it worked.
- **No frozen windows.** When an Android app closes itself, for example with Back, its window closes too.
- **No dead icons.** Uninstalling the app you last installed or updated now removes its icon. Tested with simulated events, not yet on the phone.
- **More apps accept microG.** Some apps with a recent Google Play services library refused microG because they check its signature in a newer way ([issue 13](https://github.com/FuriLabs/andromeda/issues/13)). Needs a patch to Android's `services.jar`, see below.

Based on FuriLabs' `forky` branch at `4bd8229`.

## The Android side

The Back button and the microG fix change files inside Android. They're laid over the Android image, so the image itself stays as it is, and both can be taken off again with `--remove`.

| | Make it | Install it, as root with Android off |
|---|---|---|
| Back button | `framework/navbar/build.sh` | `framework/navbar/install.sh` |
| microG fix | `framework/patch_services.py` | `framework/install.sh` |

For the microG fix, run `framework/compile.sh` afterwards with Android on, then `install.sh` again, so Android doesn't get slower. Each script explains itself at the top. The `services.jar` patch only fits the Android image it was made from, and the installer checks that.

The new windows need `aapt`, `wlrctl`, GTK 4 and libadwaita, which are listed in `debian/control`.

## Andromeda and Waydroid

Andromeda started as [Waydroid](https://github.com/waydroid/waydroid) 1.4.1, from April 2023. Both still work the same way underneath: Android runs in an LXC container on the phone's own Linux kernel, uses the device's graphics drivers, and each app gets its own window. There's no emulation.

Since then they've gone separate ways, with about 160 changes in Waydroid and 235 in Andromeda. Andromeda has picked up some of Waydroid's fixes along the way, but not all.

| | Waydroid | Andromeda |
|---|---|---|
| Made for | Any Linux PC or phone with Wayland | FuriLabs phones |
| Android | 13 (LineageOS 20) | 13 (LineageOS 20) |
| Getting Android | Downloads the image and updates it itself | Comes as FuriOS packages, updated with the system |
| Notifications | Yes, with buttons, since 1.6 | Yes, plus music controls in the phone's own player |
| Location | Not in its tools | Passed on from the phone |
| Screen on and off | Not in its tools | Android follows the phone |
| Shared files | No shared folder in its tools | `andromedafs`, a folder both sides can use |
| AppArmor | Profiles included | Removed |
| Bug report command | `waydroid bugreport` | None |

Compared at Waydroid `c75abd0` (December 2026, after 1.6.3) and Andromeda `45546b4` (December 2026), by reading the code. If you have a PC or a phone that doesn't run FuriOS, you want Waydroid.

**A note on safety:** in both, root inside Android is also root on the phone, held back by a list of blocked system calls and a few other limits. Treat Android apps with the same care as on any phone.

## Licence

GPL-3.0, like Andromeda and Waydroid. Andromeda is by FuriLabs, and Waydroid by its authors. This fork isn't made or supported by either of them.
