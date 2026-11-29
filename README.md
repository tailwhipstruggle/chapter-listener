# Chapter Listener

Play a directory of chapter recordings in a browser. Each browser remembers its place per library. The server supports seeking and downloading individual chapters while a producer replaces files.

Requires Python 3.11 or later. From this repository, run

```sh
python serve.py "./my-chapters" --title "Workshop recordings"
```

Open the local URL printed in the terminal. Put WAV, M4A, M4B, MP3, Ogg or FLAC files directly in the chosen folder. Number filenames in playback order, such as `01 - Setup.wav`. Refresh the page to see newly added chapters.

The default address is loopback. To listen from a second device, pass `--bind` with the computer's LAN IPv4 address. Anyone who can reach that port can stream and download the listed recordings. Select a directory containing audio you have permission to share with that audience.

## License

The MIT license covers the project code owned by tailwhipstruggle. The player uses the Python and browser standard libraries. Rights to recordings belong to their respective holders. [MIT license](LICENSE)
