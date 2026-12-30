# Changelog

All notable changes are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), versions follow [Semantic Versioning](https://semver.org/).

## [0.6.3] - 2026-12-30

### Fixed

- The repair issue about too little storage on the display goes as soon as there is space again, not only with the next announcement.
- Removing a display removes its repair issues, too.

## [0.6.2] - 2026-12-21

### Changed

- Several displays at the same time and speaker groups are no longer experimental: tested with a Wall Display and a Wall Display XL, which started about 0.1 s apart.

## [0.6.1] - 2026-12-07

### Changed

- Setting "Dim after" or "Screen off after" also turns dimming or turning the screen off on.

### Fixed

- Wall Display X2i: "Turn screen off when idle" and "Dim screen when idle" could not be turned on. The X2i sets their time to 0 while they are off and refuses to turn them on with 0. Now the setting and its time are written together; turning a setting on takes its last time, or 30 s for dimming and 60 s for turning off.
- CPU temperature: a sensor that is enabled when the display is set up (for example a display added again) showed "unknown" until the next poll, up to 10 minutes. It now shows its value at once.

## [0.6.0] - 2026-12-07

### Added

- Wall Display X2i: the switch "Proximity wakes screen". The X2i wakes its screen by a proximity sensor instead of a motion sensor; which one a display has is asked from it.

### Changed

- The Wall Display X2i is supported, no longer experimental: tested on firmware 2.8.5 with text to speech, an audio URL, the screen settings and the CPU temperature. Firmware 2.8.5 or later is recommended.
- Diagnostics name the sensor that wakes the screen (`wake_sensor`) and show its settings.

## [0.5.0] - 2026-12-02

### Removed

- The number "Minimum brightness": since Home Assistant 2026.12 the official Shelly integration offers the same setting as "Minimum automatic display brightness". Automations and dashboards that used it need to switch to that entity; the old entity stays as "no longer provided" until it is deleted.

## [0.4.0] - 2026-12-02

### Changed

- Requires Home Assistant 2026.12 or later

## [0.3.2] - 2026-11-28

### Fixed

- The debug log no longer names what played or where a clip came from: the line about playing a clip shows only its media type, the volume and the duration if the display reported one; a refused or failed download is logged with its reason only, without URL or host; restarting the display app logs only when it restarts.

### Changed

- The README states what is tested on the Wall Display X2i so far ([#9](https://github.com/n-schilling/ha-wall-display-plus/issues/9)): the announcement, the password, the screen settings and restarting the display app work; the switch "Motion wakes screen" is missing on purpose, and the CPU temperature stays unknown for now.

## [0.3.1] - 2026-11-27

### Added

- The Wall Display X2i (SAWD-5A1XX10EU0) can be set up, as experimental support ([#9](https://github.com/n-schilling/ha-wall-display-plus/issues/9)). It has a speaker and the same firmware as the other displays, but nobody of the project owns one, so nothing is tested yet.
- The diagnostics show what the display offers: the screen settings this integration uses (never the lock settings), every temperature the display reports with the one read as CPU temperature, and the motion sensor's settings.
- The debug log shows the display's answers to uploads, to playing a clip and to restarting the app, and every error code it returns. The README explains how to send both for a new model.

### Changed

- A rejected login is logged once, as the error code of the method, no longer in a second line.

## [0.3.0] - 2026-11-23

### Added

- The Wall Display (SAWD-0A1XX10EU1) is supported next to the Wall Display XL ([#6](https://github.com/n-schilling/ha-wall-display-plus/issues/6)). It has no motion sensor, so it gets every entity except the switch "Motion wakes screen". Measured with firmware 2.8.5: an announcement clip plays, and the password works.

### Fixed

- The CPU temperature sensor also reads the value of a Wall Display, which reports it under another name.

## [0.2.2] - 2026-11-23

### Fixed

- A display with a password can be set up and used: the password was always rejected with "The display needs a password, or the password is wrong", in setup, Reconfigure and re-authentication alike ([#8](https://github.com/n-schilling/ha-wall-display-plus/issues/8)). The display announces HTTP digest authentication but rejects it for the requests this integration sends; the login now goes into the request itself, the way the display's own web interface does it. Measured on a Wall Display XL with firmware 2.8.5.
- A rejected login is logged at debug level with the method that was called.

## [0.2.1] - 2026-11-23

### Changed

- The repository passes the HACS validation without a skipped check: the brand images in the integration's `brand` folder are enough. Nothing changes in the integration itself.

## [0.2.0] - 2026-11-10

### Security

- A URL is only downloaded from a public address. Addresses of the local network, of the Home Assistant host and its app network, link-local, reserved and multicast addresses are refused before any request goes out, also after a redirect (each of at most three is checked) and when a host name resolves to such an address (checked on the very addresses the connection uses). Home Assistant downloads a URL itself, so anyone allowed to play one could otherwise reach devices of the local network through it, including devices that switch on a plain GET request. The same applies to a media source item that points outside Home Assistant.
- Only administrators may play a URL; automations and scripts still may. Text to speech and media sources stay open to every user.
- An error message about a download no longer names the HTTP status, the kind of network error or the address; the details are only logged at debug level.
- If a password is stored and the device at the address no longer asks for it, nothing is sent to it: setup waits, a poll makes the entities unavailable at once, and a repair issue explains it. Before, a device that took over the address could receive the announcements without a login.

### Fixed

- Every poll checks the MAC of the device at the address. After an address change the integration no longer reads from or writes to another display; the entities become unavailable at once and a repair issue says so. Removing the entry deletes clips only on the configured display.
- Screen settings changed at the same time (for example by a scene) no longer overwrite each other: they are written one after another.
- If going back to the previous volume after an announcement fails, the volume is kept and tried again after five seconds and before the next clip. The announcement volume could become the music volume for good.
- `media_player.media_stop` no longer stops the display's own music while no clip of this integration plays.
- A rejected password while changing a switch, number or button starts re-authentication at once, not with the next poll.
- Unexpected answers of the display (library entries or a clip length of another shape) no longer fail a poll or an announcement.
- The length of damaged audio is estimated instead of failing the announcement.
- A firmware update shows on the device page and in the repair issue without a reload.
- Adding a display that is set up already by hand also stores the password just checked, not only the address.
- An upload or deletion updates the cache sensors with one request a few seconds later instead of a full poll.

### Changed

- Requires Home Assistant 2026.11. Installation through **Settings → Marketplace**.
- README rewritten for Home Assistant 2026.11 with diagrams of the design, an announcement and the availability, and a section on what may be played from where.
- Tests run on `pytest-homeassistant` 2026.11.1. `scripts/check.sh` runs the CI checks locally.

## [0.1.9] - 2026-11-02

### Fixed

- Audio from a URL or a media source is downloaded completely. Only the first part (about 64 KB) was read: longer clips were cut off, their length was wrong, and since that part depends on the network, the same file was uploaded to the display again and again under a new name. The 20 MB limit now applies while downloading, also without a `Content-Length` header.

### Security

- Discovery never asks for the password of a display that is set up already, and confirming a discovered display never changes the address of one. A device announcing itself under another name but reporting the MAC of a display with a password was offered for confirmation; the password typed there sent the login to that device and moved the display to its address.
- Re-entering the password checks the MAC: if the address belongs to another display by now, the password is not stored and the flow ends with "This address belongs to a different display."
- Error messages leave out user and password of a URL (`https://user:password@…`), not only its query.
- At most 4 announcements hold their audio at the same time; further ones download it once one has played. Many queued downloads of up to 20 MB each could fill the memory of the host.

### Changed

- README: without a password on the display, a device on the network can take over its address (the MAC that discovery checks is readable without login); a voice set in the options is part of the cache, only a changed default voice is not.

## [0.1.8] - 2026-10-27

### Fixed

- A display that briefly does not answer no longer becomes unavailable for 10 minutes. Firmware 2.8.4 sometimes leaves a single request unanswered for half a minute; every such hiccup made all entities unavailable until the next poll, and switching them in that time did nothing (for example *Motion wakes screen* from an automation).
  - A request that only reads is sent once more after a second. Writes are never repeated.
  - A failed poll keeps the last values and is repeated after a minute. The entities only become unavailable after three failed polls in a row, and are then polled every minute until the display answers.
  - The timeout per request is 15 instead of 20 seconds.
- An error message after a timeout names the timeout instead of ending empty ("Motion.GetConfig failed: TimeoutError").
- The Release workflow can no longer be started by hand from a branch other than `main`; a manual run from `dev` would have tagged and published untested code.

## [0.1.7] - 2026-10-12

### Changed

- At an announcement volume of 0 % (or `extra: {volume: 0}`) an announcement is skipped: no text to speech, no upload, and the next announcement no longer waits for a silent clip. With several displays, a display at 0 % is left out and the others play without waiting for it.

### Added

- README: night mode example (quieter announcements and no motion wake-up at night, alarms still loud).

## [0.1.6] - 2026-10-11

### Fixed

- The speaker no longer shows *playing* after an announcement once the display was polled: firmware 2.8.2 keeps reporting an ended alert clip as playing, so the state now comes from the speaker's own timing only.

## [0.1.5] - 2026-10-11

### Fixed

- A file that changes behind the same URL or media source is played in its new version: downloaded clips are cached by their content instead of their address. Before, the old audio played for up to 90 days.
- Stopping a clip frees the display at once: the next announcement no longer waits for the rest of the stopped clip, and the volume goes back right away.
- The cleanup never deletes an uncached clip (`cache: false`, voice assistant streams) that is still to be played.
- The speaker no longer stays *playing* for up to 10 minutes when a poll happened to read the status while its own clip played.
- A firmware without the CPU temperature, or a failure reading it, no longer makes the display unavailable; the temperature is only read while its sensor is enabled.
- No full cleanup after every clip any more (one request less for the display per announcement); expired and orphaned clips go in the daily cleanup.
- Clips keep their real file type (for example `.opus`) instead of being renamed to `.mp3`; only unusable extensions become `.mp3`.
- A broken `Content-Length` header no longer breaks a download.
- The test button falls back to Home Assistant's language when the engine has no fitting and no default language.
- An upload keeps the encoded audio in memory only once.
- "Reconfigure" on a speaker group failed with an error; it now points to **Configure**, where the group's speakers are changed.
- README: troubleshooting for the announcement volume, the model check and groups; removal of speaker groups.

## [0.1.4] - 2026-10-11

### Added

- Attribute "File prefix" on the sensor "Cached clips": the `homeassistant_<tag>_` prefix of this entry's files on the display. The texts of the clips are still not shown anywhere.

## [0.1.3] - 2026-10-11

### Fixed

- "Test announcement volume" asks the text-to-speech engine in a language it knows: Home Assistant's "de" becomes the engine's "de_DE" (Piper refused "de"); without a fitting language the engine's default language is used.

## [0.1.2] - 2026-10-11

### Added

- Button "Test announcement volume": speaks a short test sentence at the announcement volume, in Home Assistant's language (German or English), with the voice of the preferred voice assistant or the default text-to-speech engine.

## [0.1.1] - 2026-10-11

### Changed

- Only the Wall Display XL (SAWD-3A1XE10EU2) is offered and set up. Other wall displays have the same media interface but may have no speaker or motion sensor, which the firmware does not report; they are no longer offered in discovery and are refused when added by hand.

### Fixed

- Adding a display by hand no longer aborts with "already in progress" while Home Assistant shows the same display as discovered; the manual setup takes over.

## [0.1.0] - 2026-10-11

### Added

- Speaker media player: plays text to speech, media sources and audio URLs on the display's built-in speaker, as announcements. Audio is uploaded as an alert clip and played once.
- Clip cache on the display: an announcement played before starts without a new upload. Clips not played for 90 days (configurable) are deleted; clips missing on the display are uploaded again. `extra: {cache: false}` plays a clip without keeping it.
- Cache size limit, 500 MB by default (configurable): the clips played longest ago make room for new ones; a clip larger than the limit is played once and not kept.
- Clip names `homeassistant_<tag>_<key>.<ext>` (at most 50 ASCII bytes; the firmware stores up to 250): the fixed prefix shows where a file comes from, the random tag per instance keeps several Home Assistant instances on one display apart. Clips of others are never touched.
- Free storage check before every upload: at least 100 MB must stay free. Own clips are deleted first; if that is not enough, nothing is uploaded and a repair issue appears. Other files on the display are never touched.
- Maximum text length for text to speech, 500 characters by default (configurable 50–5000): longer texts are refused before the engine runs, so a text pasted by mistake costs no computing time on the host.
- Switch "Motion wakes screen", which writes to the display only when the value changes.
- Screen settings: switches for dimming, turning off and the screen saver; numbers for minimum brightness and the three timeouts (10–3600 s). Written only on change, as whole sections like the display's web interface does. Manual and automatic brightness are left out on purpose.
- Number "Announcement volume" (70 % by default, kept across restarts): the volume of every announcement without its own, `tts.speak` included. The display goes back to its previous volume afterwards, so music keeps its own volume.
- Volume per announcement: `extra: {volume: 0-1}` instead of the announcement volume; the display goes back to its previous volume afterwards, at the latest before the next announcement.
- The length of every clip is read from the audio (firmware 2.8.2 does not report it for alert clips), so the volume goes back, the next announcement starts and an uncached clip is deleted only after the clip has played.
- Diagnostic sensors: free memory, free storage, cached clips, cache size, announcement delay, app started (shows app crashes), and – disabled by default – CPU temperature and cache hit rate.
- Button "Restart display app" (only the app, not the device).
- Button "Clear speaker cache".
- Only audio is played: media sources and absolute http(s) URLs whose answer is audio. Paths of the Home Assistant instance are refused and never fetched with a signature.
- Privacy: clip file names are keyed with a random secret per display (HMAC), so they do not reveal the texts; clearing the cache creates a new secret. Diagnostics hold no address, MAC, cache keys, file names, play times or played titles. Error messages leave out URL queries and TTS engine messages. Removing the integration deletes its clips from the display.
- Polls the display every 10 minutes only (the display is a small device). Changes the integration makes, uploads and deletions of clips and failed announcements refresh at once; `homeassistant.update_entity` refreshes on demand.
- Discovery of displays on the network (zeroconf); a known display with a new address is updated only without a password and only if the device at the new address reports the same MAC.
- Setup by IP address with optional password (digest authentication), reconfiguration, re-authentication, diagnostics, a repair issue when the firmware no longer supports the speaker. English and German.
- Several displays at the same time (**experimental**): the speakers of one action call (`tts.speak` with several speakers, `play_media` with several entities, a media player group helper) play one announcement together. The audio is created once; displays that have the clip wait for those that upload it, at most 10 seconds after the first is ready. A display not ready by then does not play and is reported as an error.
- Speaker groups (**experimental**): a fixed group of speakers as its own media player, added once at least two displays are set up, members changed in its options. It waits until all members have started and reports failed members. Members are stored by their registry ID, so they stay in the group when their entity ID changes.
- Checked against the Home Assistant integration quality scale up to platinum (`quality_scale.yaml`): strict typing, 99 % test coverage, translated errors, brand images.

[0.1.9]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.9
[0.1.8]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.8
[0.1.7]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.7
[0.1.6]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.6
[0.1.5]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.5
[0.1.4]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.4
[0.1.3]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.3
[0.1.2]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.2
[0.1.1]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.1
[0.1.0]: https://github.com/n-schilling/ha-wall-display-plus/releases/tag/v0.1.0
