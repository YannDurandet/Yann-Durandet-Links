# yanndurandet.me

Plain HTML site, English and French. `README.md` maps the files. Merging to `main` puts it live through Cloudflare.

## Publish an article

Yann gives a text and a 1200×630 image. This repo is public: keep drafts out of it, and publish only when Yann says so.

1. Save the text outside the repo as `text.md`:

   ```
   ---
   title: On AI, Space & Energy
   description: One sentence for search results, social previews and the feed.
   summary: Short line on the English cards
   summary_fr: The same line in French
   image_alt: What the image shows
   map_credit: yes
   keywords: AI, space exploration
   ---

   One line per paragraph.

   ## A heading
   ```

   - The text is Yann's, word for word. Don't fix, trim or translate it; suggest edits separately.
   - Write the fields Yann didn't give, and show them to Yann. `keywords` is optional. "(en anglais)" is added to `summary_fr`.
   - `map_credit: yes` adds the OpenStreetMap credit, which art made from a map needs.
   - Links, `**bold**` and `*italic*` work. Lists, quotes and images stop the script, because the site has no style for them. A backslash keeps a symbol literal: `\*`.
2. Run `python3 scripts/publish.py text.md art.png` (needs Pillow). Card images are cut from the middle of the art; if Yann made a 712×96 strip, add `--strip strip.png`.
3. Check the article, both homepages and both blog lists on desktop and mobile, then open a pull request. After the merge, check the live pages.

## Correct an article

Edit `articles/<slug>.md` and run `python3 scripts/publish.py`. The modified date updates itself. The URL never changes, even if the title does.

## Rules

- Don't hand-edit article pages, cards, or article entries in the feed, sitemap or `_redirects`: the script overwrites them. For the article layout, edit `scripts/article-template.html`.
- Everything else on the homepages and blog lists is edited by hand, in both languages.
- With nothing to change, the script says "Everything is up to date." Run it before committing.
- New top-level files are deployed unless `.assetsignore` lists them.
