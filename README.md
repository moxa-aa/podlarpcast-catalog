# podlarpcast-catalog

A compact podcast directory for the PodLarpCast iOS app. It is searched on the
device, so search queries never leave the phone.

Rebuilt weekly from the public [Podcast Index](https://podcastindex.org) data dump
under its [Terms of Service 2.0](https://github.com/Podcastindex-org/terms-of-service),
which allow downloading, storing and redistributing the dumps and building an
independent index from them. The Podcast Index API is not used.

| File | Contents |
|---|---|
| `catalog-core.sqlite.xz` | Russian shows and popular English shows, bundled with the app |
| `catalog-full.sqlite.xz` | Every show with a new episode in the past year |
| `manifest.json` | Build date, sizes and SHA-256 of the unpacked files |

Latest files: `https://github.com/moxa-aa/podlarpcast-catalog/releases/latest/download/<file>`

The catalog holds show metadata and the addresses of the publishers' own RSS feeds.
It contains no audio. Titles, artwork and episodes belong to their publishers.

To have a show removed, open an issue here. To remove it at the source, see section 9
of the Podcast Index terms.

    python3 build_catalog.py podcastindex_feeds.db out
