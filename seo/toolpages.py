# -*- coding: utf-8 -*-
"""The stand-alone tool pages: what each one is called, what it promises, and
the questions people ask about it. build.py turns these into /<slug>/ pages
that carry the converter's shell plus <meta name="cf-tool">, which tools.js
picks up.

Titles stay under 60 characters. Every FAQ doubles as FAQPage schema.
"""

NOTHING = 'Nothing is uploaded: the work happens inside your browser, on your own device.'

TOOLS = [
    dict(slug='compress-image', group='image', name='Compress image to a size',
         title='Free Image Compressor — to 50 KB, 100 KB, 200 KB Online',
         h1='Free image compressor: to an exact KB size',
         desc='Compress a JPG or PNG to 20 KB, 50 KB, 100 KB or any size you need for a form. Free, in your browser, nothing uploaded.',
         intro='Type the size a form asks for — 50 KB, 100 KB, 200 KB — and get a picture at or under it. The tool finds the highest quality that fits, shrinking the pixels only when it has to. ' + NOTHING,
         steps=[('Drop your photo', 'JPG, PNG, WebP, HEIC and most other image formats work. You can add several at once.'),
                ('Set the target size', 'Type it in KB, or tap one of the quick sizes. The presets fill in what common exam and government forms ask for.'),
                ('Compress and download', 'Each result shows the before and after size. Download one, or all of them as a zip.')],
         faq=[('How do I compress an image to 50 KB?', 'Drop the image, type 50 in the target box and press Compress. The tool tries JPEG qualities from high to low and, if the picture is still too large at the lowest sensible quality, scales it down a little and tries again until it fits under 50 KB.'),
              ('Will it look bad?', 'Rarely. Photographs compress remarkably well — a phone picture of several megabytes is usually fine at 100 KB. Very small targets like 20 KB force a smaller picture, which is what those forms expect anyway.'),
              ('Does it work for PNG?', 'Yes. PNG is lossless, so the only way to make one smaller is to reduce its pixels; choose PNG as the output if you must keep it as PNG, or leave the output on Auto to get a much smaller JPG or WebP.'),
              ('What sizes do Indian exam forms want?', 'They vary, so check your form. Common requirements are a JPG photo of 20–50 KB at roughly 3.5×4.5 cm and a signature of 10–20 KB. The presets on this page match those, and the passport photo tool crops to the exact shape.'),
              ('Is the image uploaded anywhere?', 'No. Compression runs in your browser, using your own device’s processor, and the image never leaves it. Nothing is sent, stored or seen by anyone, and there is no copy on a server to delete afterwards. You can watch this yourself in your browser’s Network tab while you compress.')],
         related=['resize-image', 'passport-photo', 'compress-pdf', 'crop-image']),

    dict(slug='compress-pdf', group='pdf', name='Compress PDF to a size',
         title='Free PDF Compressor — to 100 KB, 200 KB, 500 KB Online',
         h1='Free PDF compressor: to an exact KB size',
         desc='Compress a PDF to 100 KB, 200 KB, 500 KB or 1 MB for an upload limit. Free, in your browser, nothing uploaded.',
         intro='Forms and portals reject PDFs over a limit. Set the size you need and get a PDF under it. Strong compression re-renders pages as pictures, which is what makes big reductions possible; light compression keeps the text selectable. ' + NOTHING,
         steps=[('Drop the PDF', 'Scanned documents, photo PDFs and ordinary text PDFs all work.'),
                ('Choose the size and method', 'Type the limit in KB. Use Strong for scans and picture-heavy files; Light when the text must stay selectable.'),
                ('Compress and download', 'The result shows the new size. If a target is unreachable without making pages unreadable, you get the smallest readable version and a note saying so.')],
         faq=[('How do I compress a PDF to 200 KB?', 'Drop the file, type 200, keep Strong compression and press the button. Each page is redrawn as a JPEG at a resolution and quality chosen to bring the whole file under 200 KB.'),
              ('Why can I no longer select the text afterwards?', 'Strong compression turns each page into a picture, because that is the only way to shrink a scan or a photo-heavy PDF dramatically. If you need the text, use Light compression — it keeps the text but cannot shrink pictures much.'),
              ('Why did Light compression barely change the size?', 'It rewrites the file structure and removes duplicate objects. That helps files made by careless software, but a PDF that is mostly pictures is already as small as those pictures are.'),
              ('Is there a page limit?', 'No fixed limit, but a very long document takes a while because every page is rendered on your device. A hundred pages is fine; a thousand-page book will take a few minutes.'),
              ('Is my PDF uploaded?', 'No. The PDF is read and rewritten entirely inside your browser, on your own device. Nothing is uploaded, stored or seen by anyone, and there is no server copy to delete afterwards — you can verify it in your browser’s Network tab while a compression runs.')],
         related=['compress-image', 'merge-pdf', 'split-pdf', 'images-to-pdf']),

    dict(slug='passport-photo', group='image', name='Passport photo maker',
         title='Free Passport Size Photo Maker — Print Sheet, 35×45 mm, 2×2 in Online',
         h1='Free passport size photo maker',
         desc='Make a passport size photo online: crop to 35×45 mm, 2×2 inch or any size, under 50 KB if needed, plus a printable 4×6 sheet. Free, nothing uploaded.',
         intro='Crop any photo to the exact passport, visa or exam-form size, at print resolution, with a guide for where the head should sit. Get the single photo for online forms and a 4×6 inch sheet of copies for printing. ' + NOTHING,
         steps=[('Drop a photo', 'A phone picture against a plain, light wall is ideal. Face the camera straight on with a neutral expression.'),
                ('Frame it', 'Pick the size your form wants. Drag the picture and zoom until the head fills the dotted guide, roughly 70% of the frame.'),
                ('Download', 'You get the photo at the exact size, optionally under the KB limit a form asks for, and a print sheet with several copies and cutting lines.')],
         faq=[('What size is a passport photo in India?', '35 × 45 mm, with the face taking up most of the frame. Most Indian forms — passport, PAN, exams, visas — ask for this size, and it is the default here.'),
              ('What about the USA?', '2 × 2 inches (51 × 51 mm), with the head between 1 and 1⅜ inches high — that is 600 × 600 pixels at the 300 dpi print resolution forms expect. Choose the USA preset on this page and the crop frame is set to exactly that square shape.'),
              ('Can it change the background to white?', 'No. This tool crops and sizes; it does not edit the picture. Photograph against a plain white or light wall and the result is accepted by nearly every form.'),
              ('How do I print it?', 'Download the 4×6 inch sheet and print it at 100% size (no "fit to page") on photo paper at any photo shop or on a home printer. Cut along the grey lines.'),
              ('Can I keep the file under 50 KB?', 'Yes. Set the maximum file size on this page — 50 KB, or whatever limit your form shows — and the photo is saved at the highest quality that stays under it. The dimensions stay exactly the passport size you chose; only the JPEG quality steps down until the file fits.'),
              ('What is the passport photo size in pixels?', 'At the print resolution forms expect (300 DPI), 35 x 45 mm works out to 413 x 531 pixels, and the US 2 x 2 inch size is 600 x 600 pixels. Pick the preset and the download comes out at exactly that size.'),
              ('My exam form wants the photo under a KB limit — what do I do?', 'Make the photo here with the maximum file size set to the limit your form shows — 20 KB and 50 KB are the common ones. If your photo already has the right dimensions, the compress image tool takes it to an exact KB instead.')],
         related=['compress-image', 'crop-image', 'resize-image', 'remove-exif']),

    dict(slug='resize-image', group='image', name='Resize image',
         title='Free Image Resizer Online — Pixels, Percent or Presets',
         h1='Free image resizer',
         desc='Resize an image to exact pixels, a percentage, or a preset like Instagram, YouTube thumbnail or passport size. Free, in your browser, nothing uploaded.',
         intro='Set a width, a height, a percentage or a preset. Fit inside the size, fill it exactly, rotate or mirror on the way. Several images at once, all done on your device. ' + NOTHING,
         steps=[('Drop the images', 'One or many. Every common format is fine, including HEIC from an iPhone.'),
                ('Choose the size', 'Type the pixels, pick a percentage, or choose a preset. Leave the height at 0 to keep the proportions.'),
                ('Resize and download', 'Each result shows the old and new dimensions.')],
         faq=[('How do I resize an image without stretching it?', 'Type only the width (leave height at 0) and the height follows automatically. If you give both, choose "Fit inside" to avoid distortion or "Fill exactly" to crop to that exact shape.'),
              ('Can I resize to a file size in KB instead?', 'Resizing works in pixels; for a file size, use the compress image tool instead. It picks the dimensions and quality that land at or under the KB target you type — 50 KB, 100 KB or whatever the form asks for — and shows the final size before you download.'),
              ('Does resizing lose quality?', 'Making an image smaller keeps it sharp, because the pixels that remain are real. Making it larger cannot add detail that is not there — the new pixels are interpolated from their neighbours, so the result looks soft. Resize down freely; for a bigger version, start from the largest original you have.'),
              ('What sizes do social networks use?', 'Instagram posts are 1080×1080 and stories 1080×1920, YouTube thumbnails are 1280×720 and Facebook covers 820×312. All of them are presets on this page, so you pick the destination instead of typing numbers — and the picture is fitted inside the size without stretching.')],
         related=['crop-image', 'compress-image', 'passport-photo']),

    dict(slug='crop-image', group='image', name='Crop image',
         title='Free Image Cropper Online — Square, 16:9, 4:3 or Custom',
         h1='Free image cropper',
         desc='Crop an image to a square, 16:9, 4:3, 9:16 or any ratio by dragging. Free, in your browser, nothing uploaded.',
         intro='Choose a ratio, drag the picture into the frame, zoom, and download the crop. ' + NOTHING,
         steps=[('Drop an image', 'Any format, any size.'), ('Frame the crop', 'Pick a ratio, drag to position, zoom with the slider or the mouse wheel.'), ('Download', 'The cropped area at its original pixels, or scaled to a width you set.')],
         faq=[('How do I crop a photo to a square?', 'Choose the 1:1 ratio on this page, drag the picture so the part you want sits inside the frame, zoom if you need to, and press Crop. The download is a true square at the original pixels inside the frame — nothing is stretched to make it fit.'),
              ('Which ratios are available?', 'Square 1:1, 4:3, 3:2, 16:9, 9:16 for stories, 3:4, 2:3, 35:45 for passport photos — or any custom ratio you type. Pick one and the frame locks to that shape; with a custom ratio the frame follows whatever proportions you type.'),
              ('Can I make a passport photo with this?', 'Yes: the 35:45 ratio matches the Indian passport photo shape. For the full job at the exact pixel size, the passport photo tool does it in one step.'),
              ('Does the cropped image keep its format?', 'By default, yes — JPG stays JPG and PNG stays PNG. You can also switch the output to JPG, PNG or WebP while downloading, which is handy when a form insists on JPG even though your original is a PNG screenshot.'),
              ('Can I crop to an exact pixel size?', 'Set the ratio to match the shape you need and enter the output width; the height follows from the ratio automatically. For example, a 3:4 crop at 600 pixels wide comes out 600 × 800. The crop keeps the original pixels inside the frame unless you scale it.'),
              ('Does cropping reduce quality?', 'No. Cropping keeps the pixels inside the frame exactly as they are — it throws away the outside, it does not re-encode what remains. Quality only changes if you also choose to scale the result smaller or switch its format while downloading.')],
         related=['resize-image', 'passport-photo', 'compress-image']),

    dict(slug='merge-pdf', group='pdf', name='Merge PDF',
         title='Free PDF Merger Online — Combine PDFs, Nothing Uploaded',
         h1='Free PDF merger',
         desc='Combine several PDFs into one, in the order you choose. Free, no limits, in your browser — nothing uploaded.',
         intro='Drop the PDFs, put them in order, press Merge. The pages are copied into one new file without being re-rendered, so text, links and quality are untouched. ' + NOTHING,
         steps=[('Drop two or more PDFs', 'Add as many as you need.'), ('Set the order', 'Use the arrows on each row.'), ('Merge and download', 'One PDF, pages in that order.')],
         faq=[('Is there a limit on the number of files?', 'Up to 200 files at a time, of any size your device can hold in memory. The pages are copied into the new file rather than re-rendered, so a large merge is quick — and because everything runs in your browser, no file is uploaded while you combine them.'),
              ('Does merging reduce quality?', 'No. Pages are copied into the merged file exactly as they are — nothing is re-rendered, recompressed or converted — so text stays selectable, links keep working and images keep their original quality. The merged PDF is a reading copy of the same pages in a new order.'),
              ('Can I merge images and PDFs together?', 'Not directly, because a merge combines PDFs with PDFs. Convert the images first with the images to PDF tool — one PDF with a page per picture — then merge that PDF with the others here. Everything happens in your browser, so the files are never uploaded at any step.'),
              ('Can I change the order of the files?', 'Yes — the arrows on each row move it up or down, and the files are joined in the order shown. Drop them in any order and sort afterwards.'),
              ('Do bookmarks or form fields survive?', 'Page content — text, links, images — comes across exactly as it was. Document-wide extras such as bookmarks and fillable form fields do not transfer; the merged file is a clean reading copy.'),
              ('What is the merged file called?', 'merged.pdf, with every page in the order you set in the list. Rename it after downloading if you like — the name is only a default, so the file is easy to find in your Downloads folder straight after the merge finishes.'),
              ('Are my PDFs uploaded?', 'No. The merge happens entirely inside your browser, on your own device: the files are read from your disk, joined in memory and written back as one PDF. Nothing is uploaded, stored or seen by anyone at any point.')],
         related=['split-pdf', 'organize-pdf', 'images-to-pdf', 'compress-pdf']),

    dict(slug='split-pdf', group='pdf', name='Split PDF',
         title='Free PDF Splitter Online — by Pages or Ranges',
         h1='Free PDF splitter',
         desc='Split a PDF into single pages, page ranges or fixed chunks. Free, in your browser, nothing uploaded.',
         intro='Every page as its own file, the ranges you type, or chunks of a fixed length. ' + NOTHING,
         steps=[('Drop the PDF', ''), ('Choose how to split', 'Every page, ranges like 1-3, 5, 8-10, or chunks of N pages.'), ('Download', 'Several files come as one zip.')],
         faq=[('How do I extract just a few pages?', 'Choose "Page ranges", type the pages you want — for example 2, 5-7 — and tick "put the chosen pages into one PDF". Without the tick you get one file per range; with it, a single PDF holding just those pages, in the order they appear in the document.'),
              ('Does the split PDF lose quality?', 'No. Split pages are copied from the original file exactly as they are — never re-rendered or recompressed — so text stays selectable, images keep their quality and a scan splits exactly like a text PDF. Only the page grouping changes.'),
              ('How are the split files named?', 'Each file is named after the original: report-page-3.pdf for single pages, report-pages-1-5.pdf for chunks, report-5-10.pdf for a typed range — so a folder of splits stays in order.'),
              ('What is the chunks option for?', 'It cuts the document into equal parts — every 10 pages, say — which is handy for emailing a large file in pieces or splitting a scanned book into chapters.'),
              ('Does splitting work on a scanned PDF?', 'Yes. A scanned PDF splits exactly like a text PDF, because the pages are copied rather than re-rendered: each page image comes across untouched, at its original resolution, whether the page holds typed text, handwriting or a photograph.'),
              ('Can I split a very large PDF?', 'Yes, within what your device’s memory can hold. Hundreds of pages are fine on an ordinary phone or laptop; a thousand-page book will take longer because every page is handled on your device, but there is no page limit built into the tool.')],
         related=['merge-pdf', 'organize-pdf', 'rotate-pdf', 'compress-pdf']),

    dict(slug='rotate-pdf', group='pdf', name='Rotate PDF',
         title='Free PDF Rotator Online — All Pages or Some',
         h1='Free PDF rotator',
         desc='Rotate every page of a PDF, or only the pages you choose, by 90 or 180 degrees. Free, in your browser, nothing uploaded.',
         intro='Rotate the whole document, or type the pages that came out sideways. The rotation is saved in the file, so it opens the right way up everywhere. ' + NOTHING,
         steps=[('Drop the PDF', 'Several at once if you like.'), ('Choose the angle and pages', 'Leave pages empty to rotate everything.'), ('Download', '')],
         faq=[('Will the rotation stick when I open it elsewhere?', 'Yes. The rotation is written into the PDF page itself, not just shown in your viewer, so the file opens the right way up in every reader, on every device, and stays rotated when you upload it to a form or print it.'),
              ('Can I rotate only one page?', 'Yes — type its number in the pages box and only that page turns. Leave the box empty to rotate every page, or type a selection like 2, 5-7 to turn just the pages that came out sideways in a scan.'),
              ('How do I write the page selection?', 'Leave the box empty for every page, or type numbers like 2, 5-7. The direction buttons turn them 90° right, 90° left, or upside down.'),
              ('My scan opens sideways in every app — will this fix it?', 'Yes. The rotation is written into the PDF itself rather than just your viewer, so it opens the right way up in every reader on every device.'),
              ('Does rotating reduce quality?', 'No. Rotating only changes the page orientation written in the file — nothing is re-rendered or recompressed, so text, images and scans come out at exactly their original quality, just turned.')],
         related=['organize-pdf', 'split-pdf', 'merge-pdf']),

    dict(slug='organize-pdf', group='pdf', name='Organise PDF pages',
         title='Reorder PDF Pages Online — Free, Rotate & Delete, No Sign-up',
         h1='Free PDF page organiser: reorder, rotate, delete',
         desc='Reorder PDF pages free in your browser: see every page as a thumbnail, drag it into place, rotate or delete pages and save a new PDF. No sign-up, nothing uploaded.',
         intro='Every page appears as a thumbnail. Move pages with the arrows, rotate the sideways ones, cross out the ones to delete, and save. ' + NOTHING,
         steps=[('Drop the PDF', ''), ('Arrange the pages', 'Arrows move, the circle rotates, the cross deletes (press again to keep).'), ('Save the new PDF', '')],
         faq=[('How do I delete pages from a PDF?', 'Add the PDF to the organiser on this page, press the cross on each page you want gone, then save. The other pages are copied exactly as they were — nothing is re-rendered — and the new PDF keeps them in the order shown.'),
              ('Can I move a page to the front?', 'Press the left arrow on the page’s thumbnail until it reaches the front. Each press moves the page one place, and the order you see in the thumbnails is exactly the order saved into the new PDF when you download it.'),
              ('Is the original changed?', 'No. The organiser builds and downloads a new PDF with your page order; the original file on your device is never opened for writing and stays exactly as it was, so you can reorganise the same document again in a different order.'),
              ('How do I rearrange PDF pages?', 'Drop the PDF and use the arrows on each thumbnail to move pages until the order is right, then save. The pages themselves are copied exactly — only their order changes.'),
              ('Can I reorder pages and delete some at the same time?', 'Yes. Arrange the pages first, cross out the ones you do not want, and save once — the new PDF has your order without the deleted pages.')],
         related=['delete-pdf-pages', 'split-pdf', 'merge-pdf', 'rotate-pdf']),

    dict(slug='delete-pdf-pages', group='pdf', name='Delete PDF pages',
         title='Delete or Remove Pages from a PDF — Free Online, No Upload',
         h1='Free tool to delete pages from a PDF',
         desc='A free PDF page remover: click the thumbnails of the pages to remove, then save. In your browser, nothing uploaded.',
         intro='Drop the PDF, cross out the pages you do not want, save. Blank pages, scanner cover sheets, the empty form at the back — if a page should not be there, this takes it out. You can reorder and rotate the rest at the same time. ' + NOTHING,
         steps=[('Drop the PDF', ''), ('Cross out pages', 'Press the cross on each page to remove; press again to keep it.'), ('Save', 'You download a new PDF without the crossed-out pages.')],
         faq=[('How do I remove pages from a PDF?', 'Drop the PDF here, press the cross on every page you want removed, then save. You get a new PDF without those pages; the original file on your device is untouched.'),
              ('Can I remove just one page from a PDF?', 'Yes — cross out only that page and save. The remaining pages are copied exactly as they were, in the same order and at the same quality, and the original file on your device stays untouched, so you can start again if you cross the wrong page.'),
              ('Can I remove a blank page from a PDF?', 'Yes — find the blank page in the thumbnails, cross it out and save. Scanner cover sheets and the empty form page at the back go the same way, and every page you keep is copied into the new PDF exactly as it was.'),
              ('Does it re-compress the pages I keep?', 'No. The pages you keep are copied into the new PDF without any change — no re-compression, no re-rendering — so text stays selectable and images keep their original quality. Only the crossed-out pages are missing.'),
              ('Is my PDF uploaded to a server?', 'No. The pages are removed on your device, in your browser — the file never leaves it, so contracts and ID documents stay private. Nothing is uploaded, stored or seen by anyone, and there is no server copy to delete afterwards.')],
         related=['organize-pdf', 'split-pdf', 'merge-pdf', 'rotate-pdf']),

    dict(slug='images-to-pdf', group='pdf', name='Images to one PDF',
         title='Free Images to PDF Converter Online — Combine Photos',
         h1='Free images to PDF converter',
         desc='Turn several JPG, PNG or HEIC images into a single PDF, one page each, in the order you choose. Free, nothing uploaded.',
         intro='Photos of a document, scans from a phone, screenshots — drop them all and get one PDF with a page per image, on A4, Letter or pages that match the pictures. ' + NOTHING,
         steps=[('Drop the images', 'In any order; fix it with the arrows.'), ('Pick the page size and margin', 'A4 is right for most forms. "Same size as each image" keeps every pixel.'), ('Make the PDF', '')],
         faq=[('How do I make a PDF from photos on my phone?', 'Open this page on the phone, tap to choose the photos, order them and press the button. It works in Safari and Chrome without any app.'),
              ('Can I combine JPG and PNG in one PDF?', 'Yes — JPG, PNG, HEIC, WebP and the rest can be mixed freely in one PDF. Each image becomes its own page in the order you set, whatever format it arrived in, and the page size and margin you choose apply to all of them.'),
              ('Will the PDF be huge?', 'Images are stored as JPEG at the quality you set; 90% is visually lossless and keeps the file reasonable. Lower it, or compress the PDF afterwards, if there is an upload limit.'),
              ('What page size should I choose?', 'A4 suits most forms and printing in India; Letter is its US equivalent. "Same size as each image" skips the page frame entirely and keeps every pixel, which is best when the PDF is for viewing on screen rather than printing.'),
              ('Can I change the page order?', 'Yes — the arrows on each image move it up or down before you build the PDF. To rotate pages or remove some afterwards, run the finished file through the organise PDF tool.'),
              ('Will the text in my scans stay selectable?', 'No. Every page is a picture of your image, so words cannot be selected or searched. If you need the text itself, run the finished PDF through the image to text tool.'),
              ('How do I keep the file small enough to email?', 'Lower the JPEG quality a notch — scans tolerate 80% well. If it is still too big for the upload limit, the compress PDF tool squeezes it further.')],
         related=['compress-pdf', 'merge-pdf', 'pdf-to-jpg', 'organize-pdf']),

    dict(slug='image-to-text', group='other', name='Image to text (OCR)',
         title='Free Image to Text Converter — OCR Online, No Upload',
         h1='Free image to text converter (OCR)',
         desc='Extract text from a photo, screenshot or scanned PDF in your browser. English, Hindi and 18 more languages. Free, nothing uploaded.',
         intro='Read the words out of a picture or a scan and copy them as text. The recognition runs on your device, so a private document stays private. ' + NOTHING,
         steps=[('Drop images or a scanned PDF', 'Straight, sharp, well-lit pictures read best.'), ('Choose the language', 'English is the default; Hindi and other Indian languages are available.'), ('Read and copy', 'The text appears in a box you can copy from or download.')],
         faq=[('Is this really free and unlimited?', 'Yes. The recognition engine runs in your browser, so there is no server cost to pass on and no page limit — read one screenshot or a whole scanned document. English, Hindi and 18 more languages are included, and nothing you read is uploaded.'),
              ('Why is the first run slow?', 'The engine (about 4 MB) and the language file (2–15 MB) are downloaded into your browser the first time you use them. After that they are cached, so later readings start at once — and the reading itself never needed a connection, because it happens on your device.'),
              ('How accurate is it?', 'Printed text in a clear photo reads at close to 100%. Handwriting, tiny text and blurry pictures will contain mistakes — check the result before relying on it.'),
              ('Can it read Hindi?', 'Yes. Choose Hindi before you start, or English + Hindi for mixed documents. Marathi, Bengali, Tamil, Telugu, Gujarati, Kannada, Malayalam, Punjabi and Urdu are also available — twenty languages in total, and every one of them is read on your device, not on a server.'),
              ('Which languages are supported?', 'Twenty in total: English, Hindi, Marathi, Bengali, Tamil, Telugu, Gujarati, Kannada, Malayalam, Punjabi, Urdu, Arabic, Spanish, French, German, Portuguese, Russian, simplified Chinese and Japanese — plus an English + Hindi mode for mixed documents. Pick the right one before you start; the wrong language is the most common reason for gibberish output.'),
              ('What does the result look like?', 'Plain text in reading order, which you can copy or download. Layout, fonts, columns and tables are not preserved — it reads the words, not the design.'),
              ('Why is a whole paragraph missing?', 'The engine skips regions it cannot make sense of: text over a photo, watermarks behind the words, heavy skew or a deep crease. Crop tightly to the text block and straighten the photo, then try that part again.'),
              ('Does the scanned PDF get uploaded?', 'No. The scanned document is rendered and read entirely on your device — the recognition engine runs in your browser — so a private document never leaves it. Nothing is uploaded, stored or seen by anyone.')],
         related=['pdf-ocr', 'pdf-to-txt', 'compress-image']),

    dict(slug='pdf-ocr', group='other', name='PDF OCR',
         title='Free PDF OCR Online — Extract Text from a Scanned PDF',
         h1='Free PDF OCR: text from a scanned PDF',
         desc='Read the text in a scanned PDF and copy it, in your browser. English, Hindi and more. Free, nothing uploaded.',
         intro='A scanned PDF is a picture of a page. This reads the words off it, page by page, on your device. ' + NOTHING,
         steps=[('Drop the scanned PDF', 'Up to 50 pages at a time.'), ('Choose the language', ''), ('Read, copy or download', 'Page breaks are marked in the text.')],
         faq=[('Will it make my PDF searchable?', 'It gives you the text as a file you can copy or save. It does not write an invisible text layer back into the PDF.'),
              ('Why did a normal PDF come out badly?', 'If the PDF already contains real text, converting it to TXT or Word is faster and exact — those tools read the text that is already stored in the file. OCR is for scans: pages that are only pictures of text, with nothing stored underneath to read.'),
              ('Is anything uploaded?', 'No. Nothing is uploaded: the scanned PDF is rendered and read page by page inside your browser, on your own device. The text it finds appears on the page for you to copy or download, and the file itself never leaves your device.')],
         related=['image-to-text', 'pdf-to-txt', 'pdf-to-docx']),

    dict(slug='trim-video', group='media', name='Trim video',
         title='Free Video Trimmer Online — No Watermark, No Upload',
         h1='Free video trimmer, no watermark',
         desc='Cut a video to the part you want, with no watermark and no upload. Save as MP4 or WebM, in your browser.',
         intro='Pick the start and end, preview the selection, save it as MP4. No watermark, no sign-up, and the video never leaves your device. ' + NOTHING,
         steps=[('Drop the video', 'MP4, MOV from an iPhone, WebM and most others.'), ('Set the start and end', 'Play to a point and press "Start here" or "End here", or type the times.'), ('Trim and save', 'The selection is re-encoded on your device.')],
         faq=[('Is there really no watermark?', 'None, and there is nothing to pay for either. The trimmed video is re-encoded on your own device and saved without any watermark, logo or added frames — what you download is exactly the selection you made, as MP4 or WebM.'),
              ('Why does it take a while?', 'Every frame in the selection is decoded and re-encoded on your own machine. A one-minute clip takes roughly a minute. Keep the tab in front.'),
              ('Does trimming lose quality?', 'It is re-encoded, so very slightly — every frame is decoded and encoded again on your device. At the default quality the difference is not visible in ordinary footage; if the clip must stay pristine, save at a higher quality setting and accept the larger file.'),
              ('Can I remove the sound?', 'Yes — tick "Remove the sound" before saving and the video is written without its audio track. That is handy for a muted social clip, and it also makes the saved file a little smaller.'),
              ('Can I save as WebM instead of MP4?', 'Yes. Choose the format before you save: MP4 with H.264 plays on essentially every device, TV and messaging app, while WebM with VP9 is smaller at the same quality and suits websites. The sound can be kept or removed in the same pass.'),
              ('Why is trimming not instant?', 'Phone galleries cut without re-encoding. This tool re-encodes the selection frame by frame in your browser — slower, but it can also resize, change format and strip the sound in the same pass.'),
              ('How do I pick exact start and end points?', 'Type times like 0:12.5, or play the video and press "Start here" and "End here" at the right moments, then "Play selection" to check before saving.'),
              ('What is the size limit?', 'Clips up to 15 minutes. The whole video has to fit in a browser tab’s memory while it is decoded and re-encoded on your device, and longer footage runs out of room — trim a long recording in two passes if you need more.')],
         related=['mp4-to-gif', 'mov-to-mp4', 'mp3-cutter', 'mp4-to-mp3']),

    dict(slug='mp3-cutter', group='media', name='MP3 cutter',
         title='Free MP3 Cutter Online — Cut Audio, Make a Ringtone',
         h1='Free MP3 cutter and ringtone maker',
         desc='Cut an MP3 or any audio to the part you want, add a fade, save as MP3 or WAV. Free, in your browser, nothing uploaded.',
         intro='Drag the handles on the waveform, play the selection, add a fade in or out, save. Works with MP3, M4A, WAV, FLAC and the sound from a video. ' + NOTHING,
         steps=[('Drop the audio', 'Or a video — only its sound is used.'), ('Select the part', 'Drag the yellow handles or type the times. "30 s ringtone" sets a 30-second selection.'), ('Cut and save', 'MP3 at the bitrate you choose, or WAV.')],
         faq=[('How do I make a ringtone?', 'Select up to 30 seconds and save as MP3. On Android, put the file in the Ringtones folder or pick it in Settings › Sound. iPhone needs the clip added through iTunes/Finder or GarageBand.'),
              ('Does cutting an MP3 lose quality?', 'A little, because the audio is decoded and re-encoded to make the cut. Saving at 256 or 320 kbps keeps the difference inaudible on ordinary equipment; choose WAV instead if you want the selection with no further compression at all.'),
              ('Can I join two clips?', 'Not here yet. Cut each clip to the part you need first, then convert or combine the pieces as needed. Each cut is saved as its own MP3 or WAV file, at the bitrate you choose, entirely in your browser.')],
         related=['ringtone-maker', 'trim-video', 'mp4-to-mp3', 'wav-to-mp3']),

    dict(slug='ringtone-maker', group='media', name='Ringtone maker',
         title='Free Ringtone Maker Online — Cut Any Song to 30 s',
         h1='Free ringtone maker',
         desc='Cut any song to a 30-second ringtone, add a fade, save as MP3. Free, in your browser, nothing uploaded.',
         intro='Drop a song, move the selection to the part you like, press the 30-second button, save. ' + NOTHING,
         steps=[('Drop the song', ''), ('Choose the 30 seconds', 'Drag the start handle to where the good part begins and press "30 s ringtone".'), ('Save as MP3', '')],
         faq=[('How do I set it as a ringtone on Android?', 'Save the MP3 from this page, then open Settings › Sound › Phone ringtone and add it from your files — or copy the file into the Ringtones folder, after which it appears in the ringtone list. The clip is already 30 seconds or shorter, ready to use.'),
              ('And on iPhone?', 'iPhone does not accept MP3 ringtones directly. Save the clip from this page, then add it through GarageBand or iTunes/Finder as a tone — and keep it 30 seconds or shorter, because iPhones reject longer tones.'),
              ('What format does it save?', 'MP3, which Android accepts directly as a ringtone or notification sound. For an iPhone, keep the clip 30 seconds or shorter and add the same file through iTunes, Finder or GarageBand, which converts it into a tone.'),
              ('Can I fade the ends?', 'Yes — set a fade-in and a fade-out time and the clip eases in and out instead of starting and stopping abruptly. A second or two at each end is enough for a ringtone, and the preview plays the fades before you save.'),
              ('How long should a ringtone be?', 'Thirty seconds or less: iPhones reject longer ones, and on Android a short clip simply loops. The "30 s ringtone" button sets it for you.')],
         related=['mp3-cutter', 'trim-video', 'mp4-to-mp3']),

    dict(slug='mask-aadhaar', group='image', name='Mask Aadhaar number',
         title='Free Aadhaar Masking Tool \u2014 Hide First 8 Digits Online',
         h1='Free Aadhaar masking tool: hide the first 8 digits',
         desc='Mask an Aadhaar number on a photo or PDF: cover the first 8 digits and keep the last 4, as UIDAI advises. Free, in your browser, nothing uploaded.',
         intro='Share a copy of your Aadhaar without handing over the whole number. This covers the first 8 digits and leaves the last 4 readable, which is the form UIDAI itself recommends. The number is found for you, or you can draw the box by hand. ' + NOTHING,
         steps=[('Drop your Aadhaar', 'A photo, a scan or the e-Aadhaar PDF. It is read on your device \u2014 nothing is sent anywhere.'),
                ('Check the mask', 'Press Find the number and the first 8 digits are covered automatically. If the photo is tilted or blurred, draw the box yourself.'),
                ('Download the safe copy', 'The black box is burned into the pixels, so the hidden digits cannot be recovered from the file you send.')],
         faq=[('How much of an Aadhaar number should be hidden?', 'UIDAI\u2019s masked Aadhaar shows only the last 4 digits, so the first 8 are covered. That is what this tool does by default \u2014 enough to identify the document as yours, without giving away the full number.'),
              ('Can the hidden digits be recovered from the file?', 'No. Drawing a black rectangle on a PDF leaves the real text underneath, where copy-paste or any text extractor will find it. This tool flattens the page to an image and paints the mask into the pixels, so there is nothing left to recover.'),
              ('It did not find the number \u2014 what now?', 'Press Draw a box and drag across the digits yourself. Automatic reading struggles with a tilted photo, heavy glare, a low-resolution scan or a coloured background. The manual box always works.'),
              ('Should I cover the QR code as well?', 'Usually yes. The QR code on an Aadhaar carries the full record \u2014 name, address, date of birth and the number. Masking the printed digits alone still leaves all of that readable by anyone with a scanner. Draw a second box over the QR code before you download.'),
              ('Is masked Aadhaar accepted as proof?', 'It is accepted in many places that only need to see which document you hold, and UIDAI publishes masked Aadhaar for exactly that use. Some verifications still require the full number, so check what you are being asked for.'),
              ('Is my Aadhaar uploaded anywhere?', 'No. The picture is decoded, masked and re-encoded inside your browser. Open your developer tools, watch the Network tab while you use it, and you will see nothing leave your device.')],
         related=['remove-exif', 'compress-image', 'scan-document', 'images-to-pdf']),

    dict(slug='remove-exif', group='image', name='Remove EXIF / metadata',
         title='Free EXIF Remover — Strip Photo Metadata Online, Private',
         h1='Free EXIF remover: view and strip photo metadata',
         desc='See the hidden metadata in a photo — camera, date, GPS location — and remove it without re-encoding. Free, in your browser, nothing uploaded.',
         intro='Photos carry the camera model, the date and often the exact GPS location of where they were taken. See what yours reveal, then strip it. JPEG, PNG and WebP are cleaned without touching the picture itself. ' + NOTHING,
         steps=[('Drop the photos', 'The metadata is shown at once, including any location.'), ('Check what is there', 'A red GPS line means the photo says where it was taken.'), ('Remove and download', 'The picture is identical; the data is gone.')],
         uses_h='When to strip a photo\u2019s metadata',
         uses=[('Before sharing photos publicly',
                'A photo posted to a classified ad, a marketplace listing or a public page can carry the GPS coordinates of your home. Strip the metadata first and the picture shows only what it shows.'),
               ('Photos of documents and ID proofs',
                'Photos sent for verification carry the phone model and the exact time they were taken. Removing the metadata leaves a clean file that says nothing beyond the document itself.'),
               ('Property and selling listings',
                'Listing photos taken at a property reveal its exact location through GPS tags, even when the address is kept vague in the listing text. Clean them before uploading.')],
         faq=[('Does removing EXIF reduce image quality?', 'Not for JPEG, PNG or WebP — the metadata segments are cut out and the image data is copied byte for byte. Other formats are re-saved as JPEG at high quality.'),
              ('Why is the file only slightly smaller?', 'Metadata is usually a few kilobytes; an embedded preview thumbnail can be tens of kilobytes, which is where any real saving comes from. The picture itself is copied byte for byte, so the file size mostly stays the same — what leaves is the data about the photo, not the photo.'),
              ('Does WhatsApp remove EXIF?', 'WhatsApp and most social networks strip it on upload, but email, cloud drives and many websites do not. Cleaning it yourself is the only way to be sure.'),
              ('Will my photo appear rotated afterwards?', 'No. If the photo relied on an orientation tag, it is re-saved the right way up so it still displays correctly. That matters because the strip removes the tag — without the re-save, the picture would fall back to its stored sideways orientation in many viewers.'),
              ('Can a photo really reveal where I live?', 'Yes, if it was taken at home with location tagging on. The GPS coordinates sit in the EXIF data, accurate to a few metres, and anyone who downloads the original file can read them with a free viewer — including this site\u2019s metadata viewer. Photos sent through WhatsApp are stripped by WhatsApp itself; photos shared as files, by email or on most websites are not.'),
              ('Does removing EXIF change the photo itself?', 'No. For JPEG, PNG and WebP the picture data is copied byte for byte; only the metadata segments are cut. The cleaned photo looks identical, pixel for pixel — it simply no longer says where, when or with what it was taken.'),
              ('How do I check what my photo reveals before I share it?', 'Drop it on the view metadata tool first: any GPS location is shown in red at the top of the list. If it is there, strip it here and share the cleaned copy.')],
         related=['view-metadata', 'compress-image', 'heic-to-jpg']),

    dict(slug='view-metadata', group='image', name='View photo metadata',
         title='Free Photo Metadata Viewer — EXIF, GPS, Camera Online',
         h1='Free photo metadata viewer',
         desc='See the EXIF data in a photo: camera, lens, settings, date and GPS location. In your browser, nothing uploaded.',
         intro='Drop a photo and see everything it records about itself. Remove it in one click if you like. ' + NOTHING,
         steps=[('Drop a photo', ''), ('Read the data', 'Camera, lens, exposure, date, software and location if present.'), ('Optionally remove it', '')],
         faq=[('Where is the GPS location shown?', 'In red at the top of the list, with a map link, when the photo has one. Photos from phones often do, unless location tagging is off in the camera settings — which is exactly what this check tells you about a photo before you share it.'),
              ('Can I edit the metadata?', 'Not here — this tool only views metadata, and can remove it in one click. Editing fields such as the date or camera name would mean rewriting the file, which risks corrupting the picture; viewing and stripping are the safe operations.')],
         related=['remove-exif', 'compress-image']),

    dict(slug='scan-document', group='pdf', name='Document scanner',
         title='Free Document Scanner \u2014 Photo to Clean PDF, No Upload',
         h1='Free document scanner',
         desc='Photograph a page and get a straight, clean scan back as a PDF or a JPG. The corners are found for you, the shadow is removed, and nothing is uploaded.',
         intro=('A photograph of a document is not a scan. It leans, the lamp puts a grey gradient down one side, and the paper is never quite white. '
                'This tool fixes all three: it finds the four corners of the page, pulls the picture flat so the edges are square again, divides out the '
                'shadow so the paper goes white and the ink goes black, and saves the result as a PDF or an image with a real resolution written into it. '
                'Photograph several pages and they become one PDF, in the order you dropped them. ') + NOTHING,
         steps=[('Photograph the page', 'Lay it on a surface that is not the same colour as the paper, and get all four corners in the frame. Straight overhead is best but an angle is fine \u2014 that is what the straightening is for.'),
                ('Check the corners', 'Four circles appear on the page it found. Drag any that sat in the wrong place; on a busy background you may want to place all four yourself.'),
                ('Pick the finish', 'Colour removes the shadow and keeps the ink as it is. Black & white is the crispest and the smallest for plain text. Greyscale sits between them.'),
                ('Save it', 'One PDF for a multi-page document, or JPG and PNG images. The resolution you choose is written into the file, so a form that checks for 300 dpi is satisfied.')],
         faq=[('How do I scan a document with my phone for free?',
               'Photograph the page, drop it here and the page is found, straightened and cleaned automatically. There is no app to install, no account, no watermark, and the photograph never leaves your phone \u2014 the whole thing runs in the browser.'),
              ('Can I scan several pages into one PDF?',
               'Yes. Drop all the photographs at once, or add them one at a time; each becomes a page in a single PDF in the order shown. Use the page buttons to check the corners on each one.'),
              ('The corners are in the wrong place. Can I fix them?',
               'Drag them. Automatic detection looks for the largest pale shape, which is the page in most photographs but not on a white table or a patterned cloth. Drag each circle onto a corner and the result is exactly as good.'),
              ('Why does my scan look better than the photograph?',
               'Two reasons. The page is pulled flat with a projective transform, so an edge photographed at an angle becomes straight rather than merely cropped. Then the tool divides the picture by a blurred copy of itself, which removes the uneven light a lamp or a window leaves behind, and stretches what is left so paper reads as white.'),
              ('Can I use this instead of a scanner app?',
               'Yes. It does the same job \u2014 detect, straighten, clean, save as PDF \u2014 with no app to install, no sign-up, no watermark and no page limit, and it does not upload your documents to anyone.'),
              ('What resolution should I choose?',
               '300 dpi for anything going to print or to an office. 200 dpi is enough for a form upload and makes a noticeably smaller file. 600 dpi only helps if you will enlarge the page or run text recognition on very small print.')],
         related=['images-to-pdf', 'pdf-ocr', 'compress-pdf', 'change-dpi']),

    dict(slug='change-dpi', group='image', name='Change image DPI',
         title='Free DPI Converter \u2014 Set a Photo to 200 or 300 DPI',
         h1='Free image DPI converter',
         desc='Set a photo or signature to 200 dpi, 300 dpi or any resolution an exam form asks for, and see the printed size as you type. Free, nothing uploaded.',
         intro=('Forms ask for dots per inch because they are really asking how big the picture is on paper. A 600 by 600 photo at 300 dpi prints two inches '
                'across; the same photo at 200 dpi prints three. This tool writes that number into the file where a checker reads it \u2014 the JFIF header of a JPG, '
                'the pHYs chunk of a PNG \u2014 and can resize the pixels at the same time so the printed size comes out exactly as the form demands. '
                'It also tells you what your file says today, which for anything made by a phone or a web tool is usually nothing at all. ') + NOTHING,
         steps=[('Drop the photo or signature', 'JPG, PNG, WebP and HEIC all work, and several at once is fine.'),
                ('Type the resolution', '200 and 300 are one tap away. The line underneath shows what the file says now and what it will say afterwards, with the printed size in centimetres.'),
                ('Choose what should change', 'Writing only the number keeps every pixel and changes the printed size. Keeping the printed size resizes the pixels instead. The third option gives you an exact size in centimetres at that resolution \u2014 what a form like CCC means by "3.5 \u00d7 4.5 cm at 200 dpi".'),
                ('Save it', 'Add a KB limit if the form has one, and the result is compressed to fit with the resolution still written in.')],
         faq=[('How do I change the DPI of an image to 200 or 300?',
               'Add the photo to the DPI converter on this page, tap 200 dpi or 300 dpi, and press Set the DPI. The number is written into the file itself — the JFIF header of a JPG or the pHYs chunk of a PNG — so Photoshop, a print shop or a form validator all read it back correctly.'),
              ('My CCC form wants a 200 dpi photo. What do I do?',
               'Choose "Make it an exact printed size", set 3.5 by 4.5 cm and 200 dpi, and add the KB limit the form states. You get a 276 by 354 pixel JPG that says 200 dpi and fits the size limit \u2014 which is exactly what the form is checking.'),
              ('Does changing the DPI make my photo sharper?',
               'On its own, no. Dots per inch is a label saying how large to print the pixels you already have. If you ask to keep the printed size, the tool does resize the picture, but enlarging cannot invent detail that was never photographed \u2014 start from the largest original you have.'),
              ('Why does my photo say 96 dpi, or nothing at all?',
               'Because most phones and web tools never write the field. A picture with no resolution recorded is usually assumed to be 96 dpi by Windows and 72 dpi by older Mac software, which is why the same file prints at different sizes in different places. Writing the number removes the guesswork.'),
              ('What is the difference between DPI and pixels?',
               'Pixels are how much picture there is; dpi is how tightly they are packed when printed. 1200 pixels at 300 dpi is four inches of paper. Forms usually state both, because together they fix the printed size.'),
              ('Is the photo uploaded anywhere?', 'No. The file is read, edited and saved on your own device: the resolution number is written into the image header in your browser, and the picture never leaves it. Nothing is uploaded, stored or seen by anyone.')],
         related=['resize-image', 'compress-image', 'passport-photo', 'scan-document']),

    dict(slug='qr-code-generator', group='other', name='QR code generator',
         title='Free QR Code Generator — UPI, Wi-Fi, vCard, No Sign-up',
         h1='Free QR code generator',
         desc='Make a QR code for a link, UPI payment, Wi-Fi network, contact card, email or phone. Download as PNG or SVG. Free, no sign-up, no tracking.',
         intro='Type what the code should hold and it appears as you type. Download a sharp PNG or an SVG for print. Codes are made in your browser; nothing is stored, and the code never expires because there is no redirect service behind it. ' + NOTHING,
         steps=[('Choose what kind of code', 'Link, UPI payment, Wi-Fi, contact card, email, phone or SMS.'), ('Fill in the details', 'The preview updates live.'), ('Download', 'PNG at the size you choose, or SVG.')],
         faq=[('Is the QR code free forever?', 'Yes. The code encodes your data directly — there is no subscription, no redirect service and nothing that can expire or be switched off. A code you print today will still scan in ten years, as long as what it points to still exists.'),
              ('How do I make a UPI payment QR code?', 'Choose UPI on this page, enter your UPI ID and name, and add an amount only if you want it fixed. The finished code opens any UPI app with the payment ready to confirm — the payer just checks the name and amount before paying.'),
              ('Which size should I download?', '512 px is enough for a screen or a leaflet; use 2048 px or the SVG for posters and print, where the code must stay sharp at a large size. Bigger is always safer if the code will be scanned from a distance.'),
              ('Can I add a logo?', 'Not here. If you overlay a logo yourself afterwards, choose error correction H when you make the code, so it still scans with the middle covered — and test the printed code with two different phones before you rely on it.'),
              ('Is my data stored?', 'No. Nothing is sent anywhere: the code is drawn in your browser from the text you type, and it is never stored or tracked. That is also why the code never expires — there is no redirect service behind it that could be switched off.')],
         related=['compress-image', 'png-to-svg']),

    dict(slug='unzip', group='other', name='Unzip online',
         title='Free Online Unzip — Open ZIP, TAR, GZ in Your Browser',
         h1='Free online unzip tool',
         desc='Open a ZIP, TAR or GZ archive in your browser, see what is inside and download the files you want. Free, nothing uploaded.',
         intro='Drop the archive, tick the files, download them one by one or as a smaller zip. Nothing is extracted on a server — it all happens on your device. ' + NOTHING,
         steps=[('Drop the archive', '.zip, .tar, .tgz or .gz.'), ('Pick the files', 'Everything is ticked by default.'), ('Download', 'A single file directly; several as a zip of just those.')],
         faq=[('Can I open a zip on my phone with this?', 'Yes. Open this page in the phone’s browser, choose the zip from Files, and download what you need — no app to install. A single file downloads directly; several come as a smaller zip of just those files.'),
              ('Is there a size limit?', 'Whatever your device can hold in memory — a few hundred megabytes is fine on most phones and laptops, because the archive is opened locally rather than on a server. Very large archives on an old phone may run out of room.'),
              ('Does it handle password-protected zips?', 'Not yet. Password-protected archives cannot be opened here, because the tool reads the archive’s contents directly in your browser. Open a protected zip in a desktop archive app first, or ask whoever sent it to share an unprotected copy.'),
              ('Is the archive uploaded?', 'No. The archive is opened inside your browser, on your own device: you see what is inside and download the files you pick, without anything being extracted on a server or sent anywhere.')],
         related=['zip-to-tar', 'tar-to-zip', 'compress-pdf']),

    dict(slug='sign-pdf', group='pdf', name='Sign PDF',
         title='Free PDF Signer Online — Draw or Type a Signature',
         h1='Free PDF signer',
         desc='Draw, type or upload a signature and place it on any page of a PDF. Free, in your browser — the document is never uploaded.',
         intro='Draw your signature with a mouse or finger, type it, or upload a picture of it; drag it into place on the page; save. The contract, form or letter stays on your device throughout. ' + NOTHING,
         steps=[('Drop the PDF', ''), ('Make your signature', 'Draw it, type your name, or upload a photo of your signature on white paper.'), ('Place it and save', 'Choose the page, drag the signature where it belongs, adjust the size, save.')],
         faq=[('Is a drawn signature legally valid?', 'In most countries an electronic signature is valid for ordinary agreements when both sides intend it to be. Some documents — property, wills, certain government forms — need specific procedures. This tool adds an image; it does not create a cryptographic certificate.'),
              ('Can I sign more than one page?', 'One page per pass: place the signature and save, then drop the saved file back in and sign the next page the same way. Each save is a new file, so keep working from the latest one — the document is never uploaded at any step.'),
              ('Is my document uploaded?', 'No. That is the point of doing it here: the PDF is opened, signed and saved entirely in your browser, so a contract, form or letter never leaves your device, and there is no server copy to worry about afterwards.'),
              ('Can I add the date?', 'Yes — tick the date option and today’s date is written under the signature when you place it. The date becomes part of the saved PDF, positioned with the signature on the page you choose.')],
         related=['merge-pdf', 'compress-pdf', 'organize-pdf']),
    dict(slug='exam-form-kit', group='image', name='Exam Form Kit ZIP',
         title='Exam Form Kit — Photo + Signature ZIP at Exact Size, Free',
         h1='1-click Exam Form Kit: photo + signature in one ZIP',
         desc='Drop your photo and signature, pick your exam or portal, and download one ZIP with both files resized to the exact KB and pixels the form asks for. Free, nothing uploaded.',
         intro='Every sarkari form asks for the same two uploads and rejects both when the size is wrong. This kit does them together: choose your exam or portal, drop the photo first and the signature second, and download one ZIP — photo.jpg, signature.jpg and a checklist — each file inside the exact KB limit. ' + NOTHING,
         steps=[('Pick your exam or portal', 'Big open exams and the year-round portals (SSC, bank, railway, PAN, driving licence, scholarship) are preset. Coming from an exam page, its own sizes are already filled in.'),
                ('Drop photo, then signature', 'Photo first, signature second — use the arrows if they land the wrong way round. JPG, PNG, WebP and HEIC all work.'),
                ('Download one ZIP', 'photo.jpg and signature.jpg at the exact size, plus checklist.txt with the sizes and the official-apply reminder.')],
         faq=[('What is inside the ZIP?', 'Three files: photo.jpg and signature.jpg, each resized and compressed to the size your chosen exam or portal asks for, and checklist.txt listing the target sizes, the actual sizes made, and a reminder to submit only on the official portal.'),
              ('Which exams and portals are preset?', 'The big open exams of the season plus the evergreen ones — SSC, bank (IBPS pattern), railway, PAN card, driving licence, passport and scholarship. If you arrive from an exam page on this site, that exam\u2019s own photo and signature sizes are filled in automatically; you can also type any KB limit yourself.'),
              ('My form wants a different size. Can I change it?', 'Yes. The photo and signature KB boxes and pixel boxes are editable — type what your notification says and the kit uses your numbers instead of the preset. Always match the official notice; portals change sizes between cycles.'),
              ('Will the photo be cropped?', 'Only when the preset has exact pixels (for example 413 × 531). Then the photo is centre-cropped to that shape — keep your face in the middle of the frame. With no pixel size set, only the file size changes and nothing is cut.'),
              ('Are my photo and signature uploaded?', 'No. Both files are resized, compressed and zipped inside your browser, on your own device. Nothing is uploaded, stored or seen by anyone — which matters, because these are the two files every form uses to identify you.')],
         related=['compress-image', 'passport-photo', 'resize-image', 'compress-pdf']),

    dict(slug='watermark-pdf', group='pdf', name='Watermark PDF',
         title='Free PDF Watermark Online — Add Text Watermark, No Upload',
         h1='Free PDF watermark tool',
         desc='Add a text watermark — CONFIDENTIAL, DRAFT, your name — diagonally or straight across every page of a PDF. Free, in your browser, nothing uploaded.',
         intro='Type the words, choose how strong they look, and every page gets the watermark written into the file itself. For notes you share, documents you send for checking, and copies that should not travel further. ' + NOTHING,
         steps=[('Drop the PDF', 'One file, up to 50 MB — it is handled on your device, so very large files depend on its memory.'),
                ('Type the watermark', 'CONFIDENTIAL, DRAFT, SAMPLE, your name or your institute. Choose diagonal or straight, size and how faint it sits.'),
                ('Download', 'A new PDF with the watermark on every page; the original is untouched.')],
         faq=[('Can the watermark be removed afterwards?', 'It is written into each page as real content, so it does not come off with one click — but no watermark is proof against a determined editor. Treat it as a clear label and a deterrent, not a lock. For a document that must not be copied at all, do not send the file.'),
              ('Will it cover the text?', 'You choose how faint it is. The default is light enough to read through comfortably while still being impossible to miss. Make it stronger for a SAMPLE or DRAFT stamp, fainter for a name across study notes.'),
              ('Does it work on a scanned PDF?', 'Yes. The watermark is drawn over each page, scanned or typed, so a photo PDF, a marksheet scan and a typed letter all take it the same way. The pages underneath are not re-rendered, so quality does not change.'),
              ('Can I watermark only some pages?', 'Type the pages — for example 2, 5-7 — and only those get the watermark. Leave the box empty for every page, which is what most people want.'),
              ('Is my PDF uploaded?', 'No. The watermark is added inside your browser, on your own device. The document is never uploaded, stored or seen by anyone, and there is no server copy to delete afterwards.')],
         related=['sign-pdf', 'merge-pdf', 'compress-pdf', 'organize-pdf']),

    dict(slug='add-page-numbers', group='pdf', name='Add page numbers to PDF',
         title='Add Page Numbers to PDF Online — Free, No Upload',
         h1='Free tool to add page numbers to a PDF',
         desc='Number every page of a PDF — bottom centre, corners, Page 1 of 10 or 1/10 — starting from any number. Free, in your browser, nothing uploaded.',
         intro='Project reports, assignments, scanned notes and application bundles all read better numbered. Choose where the number sits and how it is written; it is stamped into every page of a new PDF. ' + NOTHING,
         steps=[('Drop the PDF', 'One file, up to 50 MB. Scanned and typed PDFs both work.'),
                ('Choose position and style', 'Bottom centre is the usual choice. Styles: 1, Page 1, Page 1 of 10, or 1/10. Start from any number and skip the first page if it is a cover.'),
                ('Download', 'The numbered PDF; your original stays as it was.')],
         faq=[('Can I start numbering from a number other than 1?', 'Yes — set the starting number and the first numbered page carries it, counting up from there. That is what you want when the PDF is one chapter of a longer document or continues from a printed part.'),
              ('Can I skip the cover page?', 'Yes. Tick "skip the first page" and the cover stays clean while the next page starts the numbering. Combined with a starting number, you can match almost any report format a college or office asks for.'),
              ('What does "Page 1 of 10" need?', 'Nothing extra — the tool counts the pages itself and writes the total on every page. If you skip the cover, the total counts the numbered pages, so the last page always matches.'),
              ('Will the numbers cover my text?', 'They sit in the margin at the position you choose, small and clear of the page content on ordinary documents. If your pages run text right to the edge, pick the corner with the most empty space.'),
              ('Is my PDF uploaded?', 'No. The numbers are stamped inside your browser, on your own device. The file is never uploaded, stored or seen by anyone.')],
         related=['merge-pdf', 'organize-pdf', 'watermark-pdf', 'compress-pdf']),
]

GROUPS = [('image', 'Image tools'), ('pdf', 'PDF tools'), ('media', 'Audio & video'), ('other', 'Other tools')]

# The home page lists every tool, most used first. Until the counters have
# something to say, this is the order — by search demand, most to least.
RAIL_ORDER = ['exam-form-kit', 'compress-image', 'compress-pdf', 'mask-aadhaar', 'passport-photo', 'scan-document', 'merge-pdf', 'image-to-text', 'change-dpi', 'resize-image',
              'images-to-pdf', 'split-pdf', 'sign-pdf', 'crop-image', 'qr-code-generator', 'remove-exif', 'trim-video',
              'mp3-cutter', 'pdf-ocr', 'organize-pdf', 'delete-pdf-pages', 'rotate-pdf', 'watermark-pdf', 'add-page-numbers', 'unzip', 'ringtone-maker', 'view-metadata']
GROUP_FAM = {'image': 'image', 'pdf': 'doc', 'media': 'video', 'other': 'data'}
# one line under the name in the rail, and the glyph beside it (sprite ids in index.html)
RAIL_META = {
    'compress-image':    ('Down to 20\u2013500 KB for any form', 'compress'),
    'compress-pdf':      ('Under 100 KB to 1 MB limits', 'pdf'),
    'mask-aadhaar':      ('Hide the first 8 digits, keep the last 4', 'shield'),
    'passport-photo':    ('35\u00d745 mm, print sheet, under 50 KB', 'portrait'),
    'resize-image':      ('Pixels, percent or social presets', 'resize'),
    'crop-image':        ('Square, 16:9, 9:16 or custom', 'crop'),
    'merge-pdf':         ('Several PDFs into one', 'merge'),
    'split-pdf':         ('Pages or ranges into files', 'split'),
    'rotate-pdf':        ('Fix sideways pages', 'rotate'),
    'organize-pdf':      ('Move, rotate, delete pages', 'grid'),
    'delete-pdf-pages':  ('Remove pages by thumbnail', 'grid'),
    'images-to-pdf':     ('Photos into one PDF', 'stack'),
    'image-to-text':     ('Copy text from a photo', 'scan'),
    'pdf-ocr':           ('Text from a scanned PDF', 'scan'),
    'trim-video':        ('Cut a clip, no watermark', 'video'),
    'mp3-cutter':        ('Cut audio, add a fade', 'audio'),
    'ringtone-maker':    ('30-second clip from a song', 'audio'),
    'remove-exif':       ('Strip camera and GPS data', 'shield'),
    'view-metadata':     ('See what a photo reveals', 'shield'),
    'scan-document':     ('Photo of a page \u2192 clean PDF', 'scan'),
    'change-dpi':        ('200 or 300 dpi for exam forms', 'dpi'),
    'qr-code-generator': ('Link, UPI, Wi\u2011Fi, vCard', 'qr'),
    'unzip':             ('Open ZIP or TAR, pick files', 'box'),
    'sign-pdf':          ('Draw or type, place, save', 'pen'),
    'exam-form-kit':     ('Photo + signature ZIP, exact size', 'box'),
    'watermark-pdf':     ('CONFIDENTIAL across every page', 'pen'),
    'add-page-numbers':  ('Page 1 of 10, any position', 'grid'),
}

# /compress-image-to-50kb/ and friends: the same tool, preset, with its own copy
KB_PAGES = {
    # Every one of these is a phrase Google itself suggests for "compress image
    # to" / "compress pdf to", which is where this site's demand actually is:
    # a third of its search queries name an exact KB or MB target.
    'compress-image': [15, 20, 30, 40, 50, 100, 200, 500, 1024],
    'compress-pdf': [50, 100, 200, 300, 400, 500, 1024, 2048],
}


def kb_label(kb):
    return '%d MB' % (kb // 1024) if kb >= 1024 and kb % 1024 == 0 else '%d KB' % kb


def kb_slug(kb):
    return '%dmb' % (kb // 1024) if kb >= 1024 and kb % 1024 == 0 else '%dkb' % kb


# Per-page CTR overrides for individual KB pages whose search query is an
# exact size phrase (18 Nov 2026: "compress pdf to 300kb" — 91 impressions,
# 0 clicks on the shared template title). Keyed by slug; title + desc only.
KB_OVERRIDES = {
    'compress-pdf-to-300kb': (
        'Compress PDF to 300KB Online Free — No Upload, No Sign-Up',
        'Compress a PDF to 300KB or under — the exact size portals ask for, already preset on this page. '
        'Drop the file, press the button, download. Free, no sign-up, and nothing is uploaded: it runs in your browser.'),
    'compress-pdf-to-100kb': (
        'Compress PDF to 100KB Online Free — No Upload, No Sign-Up',
        'Compress a PDF to 100KB or under — the size form portals set for document uploads, already preset on this page. '
        'Drop the file, press the button, download. Free, no sign-up, and nothing is uploaded: it runs in your browser.'),
    'compress-pdf-to-2mb': (
        'Compress PDF to 2MB Online Free — No Upload, No Sign-Up',
        'Compress a PDF to 2MB or under — already preset on this page. Small enough to email and upload anywhere, '
        'big enough to look like the original. Free, no sign-up, and nothing is uploaded: it runs in your browser.'),
    'compress-image-to-40kb': (
        'Compress Image to 40KB Online Free — No Upload, No Sign-Up',
        'Compress a JPG or PNG photo to 40KB or under — the size exam and job forms ask for, already preset on this page. '
        'Free, no sign-up, and nothing is uploaded: it runs in your browser.'),
}


# Per-page content overrides for the size pages people actually search for
# (1 Dec 2026 GSC fix round: these pages lost most of their impressions in
# the November core update while their rankings held — the shared template
# was too thin to keep showing for the range of queries they used to win).
# 'intro' replaces the template intro, 'uses' renders as its own section
# (uses_h is its heading), 'faq' is appended to the template questions.
KB_CONTENT_OVERRIDES = {
    'compress-pdf-to-100kb': {
        'intro': ('100 KB is the ceiling many uploads set for a document PDF — a marksheet, a certificate, an ID proof. '
                  'Drop the PDF and it comes back under 100 KB, the target already set. Strong compression redraws the '
                  'pages as pictures at the size the target needs; Light compression keeps the text selectable. ') + NOTHING,
        'uses_h': 'Where you need a PDF under 100 KB',
        'uses': [('Job and exam form uploads',
                  'Document uploads on application forms are often capped at 100 KB or 200 KB per file. A phone scan of a '
                  'single page usually starts at 1–3 MB, so it has to come down a long way — that is the job this page is preset for.'),
                 ('Certificates and marksheets',
                  'A scanned marksheet or certificate that will be read on screen, not printed, loses nothing that matters '
                  'at 100 KB: names, marks and seals stay readable at the resolution the tool picks.'),
                 ('Email and messaging attachments',
                  'When a PDF has to travel by email or a messaging app and the original scan is several MB, a 100 KB '
                  'version sends instantly and opens fast on the other side.')],
        'faq': [('My scan is 5 MB. Can it really reach 100 KB?',
                 'Yes, if the pages stay readable at the smaller size. Strong compression redraws each page as a picture '
                 'sized for the target, and a one- or two-page scan reaches 100 KB comfortably. A long, dense document may '
                 'not — then you get the smallest readable version and a note saying so, rather than a blur.'),
                ('The portal still rejects my 100 KB PDF. Why?',
                 'Size is only one of the checks. Portals also reject the wrong file type (a JPG renamed to .pdf), extra '
                 'pages merged in that the notice does not ask for, or a file name with spaces and special characters. '
                 'Compress here first, then check the name and page count against what the notice asks.'),
                ('100 KB or 200 KB — which page should I use?',
                 'Use the exact number your form or notice states. If it says up to 100 KB, this page; up to 200 KB, the '
                 '200 KB page. A bigger target keeps more detail, so never compress further than the form asks.')]},
    'compress-pdf-to-300kb': {
        'intro': ('300 KB is the document size a large share of online application forms ask for — big enough for a '
                  'clear multi-page scan, small enough for a portal to accept. The target is already set: drop the PDF '
                  'and download it back under 300 KB. ') + NOTHING,
        'uses_h': 'Where you need a PDF under 300 KB',
        'uses': [('Application-form document uploads',
                  'Marksheets, certificates and category or income proofs are commonly asked as one PDF under 300 KB. '
                  'Merge the pages first if they are separate scans, then bring the merged file under the limit here.'),
                 ('Scanned documents that stay sharp',
                  'At 300 KB a two- to four-page scan keeps print-readable detail — the middle ground between the tight '
                  '100 KB pages and a full-size scan.'),
                 ('One PDF instead of many photos',
                  'Portals that ask for one PDF of all your documents reject a pile of JPGs. Put the pages into one PDF '
                  'with the images-to-PDF tool, then set its size here.')],
        'faq': [('How many pages can fit in 300 KB?',
                 'It depends on the pages. A clean text page redraws to roughly 40–80 KB at readable quality, so three '
                 'to five pages is typical; photo-heavy pages take more. If the file cannot reach 300 KB readably, you '
                 'get the smallest readable version and a note saying so.'),
                ('Should I use Strong or Light compression for 300 KB?',
                 'Strong, for scans and photo PDFs — it is the mode that can move megabytes. Light keeps the text '
                 'selectable and only rewrites the file structure, so it suits a text PDF that is only slightly over '
                 'the limit.')]},
    'compress-pdf-to-2mb': {
        'intro': ('2 MB is the comfortable size: small enough to email and upload anywhere, big enough that a document '
                  'looks exactly like the original. The target is preset — drop the PDF and get it back under 2 MB. ') + NOTHING,
        'uses_h': 'Where you need a PDF under 2 MB',
        'uses': [('Email attachments',
                  'A scan that starts at 10–20 MB bounces off slow connections and fills inboxes. At 2 MB the same '
                  'document sends in seconds and still prints cleanly.'),
                 ('Applications that allow up to 2 MB',
                  'Where a portal allows 2 MB, use the room: the pages keep near-original quality instead of being '
                  'squeezed to a smaller cap meant for tighter forms.'),
                 ('Keeping records digitally',
                  'Bills, agreements and records you keep on a drive or in the cloud stay readable for years at 2 MB a '
                  'file, without a folder of 20 MB scans eating the space.')],
        'faq': [('Will a 2 MB PDF print well?',
                 'Yes. Pages are redrawn at a resolution picked for the 2 MB target, which for typical documents is at '
                 'or near print quality. Only a poster-size print would want the untouched original.'),
                ('My PDF is already under 2 MB. Should I compress it anyway?',
                 'There is nothing to gain — the tool tells you it is already under the target. Compressing again can '
                 'only redraw pages that did not need it.')]},
    'compress-image-to-40kb': {
        'intro': ('40 KB is the photo size Indian exam and job forms ask for again and again — big enough for a clear '
                  'face photo, small enough for the portal to accept. The target is preset: drop the photo and download '
                  'it back under 40 KB. ') + NOTHING,
        'uses_h': 'Where you need a photo under 40 KB',
        'uses': [('Exam and job form photos',
                  'Forms that state a photo of 20–50 KB reject files that are bigger — and sometimes smaller — than the '
                  'band. 40 KB sits safely inside it, at roughly 500 pixels wide: clearly recognisable on an admit card.'),
                 ('Photo and signature sets',
                  'When the same form also wants a signature in a small KB band, prepare both here: the photo at 40 KB, '
                  'and the signature on the 20 KB or 30 KB page.'),
                 ('Profile and ID uploads',
                  'Any portal that caps a profile or ID photo at 50 KB accepts a 40 KB file with room to spare.')],
        'faq': [('What dimensions work best for a 40 KB photo?',
                 'The size forms pair with this KB band is usually a passport-style 3.5 × 4.5 cm photo — about 413 × 531 '
                 'pixels at 300 dpi, or 276 × 354 at 200 dpi. Use the passport photo tool for the exact shape first, '
                 'then this page for the exact file size.'),
                ('My photo is under 40 KB already, but the form rejects it. Why?',
                 'Then the problem is not the file size: check the dimensions the notice states, that the file is a JPG '
                 '(not a PNG or a renamed file), and that the background and face size match the rules. Your exam\u2019s '
                 'photo guide lists all three.')]},
}


def kb_page(base, kb):
    """A landing page for one fixed size target."""
    lab = kb_label(kb)
    kind = 'image' if base['slug'] == 'compress-image' else 'PDF'
    d = dict(base)
    d['slug'] = '%s-to-%s' % (base['slug'], kb_slug(kb))
    d['preset'] = {'kb': kb}
    d['parent'] = base['slug']
    if kind == 'image':
        d['title'] = 'Compress Image to %s — Free Online Tool, No Upload' % lab
        d['h1'] = 'Free image compressor to %s' % lab
        d['desc'] = 'Reduce a JPG or PNG to exactly %s for a form or upload — the target is preset, at the best quality that fits. Free, no sign-up, nothing uploaded.' % lab
        d['intro'] = ('Drop the picture and it comes back under %s — the target is already set. The tool keeps the highest quality that fits and only '
                      'shrinks the pixels if it has to. ' % lab) + NOTHING
        d['faq'] = [('How do I reduce a photo to %s?' % lab, 'Add your photo to the image compressor on this page — the target is already set to %s, so you only press Compress and download the result. The compressor keeps the highest quality that fits under %s and only shrinks the pixels if it has to. Several photos can be done at once, and nothing is uploaded: the compression runs in your browser.' % (lab, lab)),
                    ('Will a %s image still look good?' % lab, {15: 'Only for something simple. 15 KB is signature territory — black ink on white compresses to almost nothing, so it stays crisp. A face photo at 15 KB has to drop to roughly 300 pixels across and will look soft.',
                                                              20: 'At 20 KB the picture has to be small — a few hundred pixels across — which is exactly what forms asking for 20 KB expect, such as a signature or a thumbnail photo.',
                                                              30: 'For a signature or a scanned form, easily. For a face, 30 KB gives about 400 pixels across: readable on screen, a little soft if printed.',
                                                              40: 'Yes. 40 KB is the size many Indian exam forms ask for, and it holds a face photo around 500 pixels wide — enough to be clearly recognisable.',
                                                              50: 'Yes for a photo of a face or a document: 50 KB holds a sharp picture around 600 pixels wide, which is what passport-style uploads want.',
                                                              100: 'Yes. 100 KB holds a clear picture around 1000 pixels wide — sharp enough for any form, for a profile picture and for most web use. A phone photo of several megabytes usually reaches 100 KB with no visible difference at normal viewing size.',
                                                              200: 'Comfortably. 200 KB is enough for a full-screen photo at good quality — a detailed picture around 1600 pixels wide. Only a very large print would want more; for forms, websites and sharing, 200 KB is generous.',
                                                              500: 'Easily. 500 KB is a large, high-quality image — close to full camera resolution for most photos. Only the biggest camera files need any visible compression to reach it, and even then the difference shows only at full zoom.',
                                                              1024: 'There is nothing to worry about at 1 MB. That is a full-resolution photo at high quality; the limit exists to stop a 12 MB camera file, not to force any visible loss.'}[kb]),
                    ('What if the form also wants specific dimensions?', 'Use a preset size when you compress — the exam photo, signature and passport presets set the dimensions for you — or crop the picture first with the passport photo tool for an exact shape such as 35 × 45 mm. Then apply the %s target on top, so the finished file has both the right dimensions and the right file size.' % lab),
                    ('Is the picture uploaded?', 'No. Everything runs in your browser, on your own device: the picture is read, compressed and saved without ever leaving it. There is no server copy to delete afterwards, and you can check this yourself in your browser’s Network tab while a compression runs — no request carries your file out.')]
        d['steps'] = [('Drop your photo', 'JPG, PNG, WebP, HEIC and most other image formats work. You can add several at once.'),
                      ('Target: %s' % lab, 'The size is already set to %s — the exact limit forms ask for. Change it only if your form asks for a different size.' % lab),
                      ('Compress and download', 'Each result shows the before and after size, at or under %s. Download one, or all of them as a zip.' % lab)]
        d['related'] = [base['slug'] + '-to-' + kb_slug(k) for k in KB_PAGES['compress-image'] if k != kb] + ['passport-photo', 'resize-image']
    else:
        d['title'] = 'Compress PDF to %s — Free Online Tool, No Upload' % lab
        d['h1'] = 'Free PDF compressor to %s' % lab
        d['desc'] = 'Shrink a PDF to exactly %s — the target is preset, no slider guessing. Free, no sign-up, and the file is never uploaded: it compresses in your browser.' % lab
        d['intro'] = ('Drop the PDF and get it back under %s — the target is preset. Strong compression redraws pages to fit; light compression keeps the text selectable. ' % lab) + NOTHING
        d['faq'] = [('How do I compress a PDF to %s?' % lab, 'The target %s is already set on the PDF compressor on this page, so add the PDF, keep Strong compression for scans and picture-heavy PDFs, press the button and download. Strong compression redraws each page as a picture at the resolution needed to bring the whole file under %s.' % (lab, lab)),
                    ('My PDF is in MB — how do I reduce it to %s?' % lab, 'The target is already set to %s. A scanned or photo-heavy PDF sits in MB because every page is a picture, and Strong compression redraws those pages at the size needed to come down to %s. If a file cannot reach it without turning unreadable, you get the smallest readable version and a note saying so.' % (lab, lab)),
                    ('Will the text still be readable?', 'Yes. Pages are redrawn at the resolution needed to hit %s; if that would make them unreadable you get the smallest readable version and a note instead.' % lab),
                    ('Can I keep the text selectable?', 'Choose Light compression when you compress the PDF. Light compression rewrites the file structure and keeps the text as real, selectable text, but it cannot shrink the pictures inside a scan by much — so a scanned or photo-heavy PDF may not reach %s that way. Use Strong compression when the size limit matters more than selectable text.' % lab),
                    ('Is the PDF uploaded?', 'No. The PDF is read, compressed and rewritten entirely inside your browser, on your own device — it never leaves it. That is why there is nothing to delete afterwards: nothing was ever sent. You can verify it in your browser’s Network tab while the compression runs.')]
        d['steps'] = [('Drop the PDF', 'Scanned documents, photo PDFs and ordinary text PDFs all work.'),
                      ('Target: %s' % lab, 'The limit is already set to %s. Use Strong compression for scans and picture-heavy files; Light when the text must stay selectable.' % lab),
                      ('Compress and download', 'The result shows the new size, at or under %s. If a target is unreachable without making pages unreadable, you get the smallest readable version and a note saying so.' % lab)]
        d['related'] = [base['slug'] + '-to-' + kb_slug(k) for k in KB_PAGES['compress-pdf'] if k != kb] + ['merge-pdf', 'images-to-pdf']
    if d['slug'] in KB_OVERRIDES:
        d['title'], d['desc'] = KB_OVERRIDES[d['slug']]
    _c = KB_CONTENT_OVERRIDES.get(d['slug'])
    if _c:
        if _c.get('intro'):
            d['intro'] = _c['intro']
        if _c.get('uses'):
            d['uses'] = _c['uses']
            d['uses_h'] = _c.get('uses_h', 'Where you need it')
        if _c.get('faq'):
            d['faq'] = d['faq'] + _c['faq']
    return d


DPI_PAGES = [200, 300, 600]


def dpi_page(base, dpi):
    """A landing page for one fixed resolution."""
    d = dict(base)
    d['slug'] = '%d-dpi-converter' % dpi
    d['preset'] = {'dpi': dpi}
    d['parent'] = base['slug']
    d['title'] = 'Free %d DPI Converter \u2014 Set Any Photo to %d DPI' % (dpi, dpi)
    d['h1'] = 'Free %d dpi converter' % dpi
    d['desc'] = ('Set a photo or signature to %d dpi for a form or a print, with the printed size shown as you type. '
                 'Free, in your browser, nothing uploaded.' % dpi)
    d['intro'] = (('Drop the picture and it comes back saying %d dpi \u2014 the number is already filled in. You can also fix the printed size '
                   'in centimetres, so the result is exactly what the form asks for rather than merely close. ' % dpi) + NOTHING)
    use = {200: 'what most Indian exam forms ask for, CCC among them',
           300: 'the usual requirement for printing and for office documents',
           600: 'for fine print, archival scans and anything that will be enlarged'}[dpi]
    d['faq'] = [('How do I make an image %d dpi?' % dpi,
                 'Add the photo to the DPI converter on this page — %d dpi is already filled in as the resolution — and press the button. The number is written into the file itself, in the JFIF header of a JPG or the pHYs chunk of a PNG, so a form checker, Photoshop or a print shop reads back exactly %d dpi.' % (dpi, dpi)),
                ('Why %d dpi?' % dpi, {200: '200 dpi is what most Indian exam forms ask for — CCC among them — because at that packing a 3.5 × 4.5 cm photo works out to 276 × 354 pixels: small enough to upload easily, detailed enough for an admit card. Form signatures are commonly asked at 200 dpi too.',
                                       300: '300 dpi is the standard resolution for printing and for office documents: at that packing, printed text and photographs come out sharp at their real size. Print shops, offices and many form checkers ask for 300 dpi whenever the file will end up on paper.',
                                       600: '600 dpi is for fine print, archival scans and anything that will be enlarged later: packing the pixels twice as tightly as 300 dpi keeps small text and fine detail readable when the page is printed bigger than the original or examined closely.'}[dpi]),
                ('Can I also set the size in centimetres?',
                 'Yes. Choose "Make it an exact printed size", type the centimetres the form states, and the pixel count is worked out for you at %d dpi.' % dpi),
                ('Can I keep it under a KB limit too?',
                 'Yes. Type the limit into the maximum file size box when you set the DPI, and the picture is compressed to fit under it while still carrying %d dpi in its header — so the result passes both checks a form makes: the resolution it reads and the file size it weighs.' % dpi)]
    d['steps'] = [('Drop the photo or signature', 'JPG, PNG, WebP and HEIC all work, and several at once is fine.'),
                  ('Resolution: %d dpi' % dpi, '%d dpi is already filled in — %s. The line underneath shows the printed size in centimetres as you type.' % (dpi, use)),
                  ('Choose what should change', 'Writing only the number keeps every pixel and changes the printed size. Keeping the printed size resizes the pixels instead. The third option gives you an exact size in centimetres at that resolution — what a form like CCC means by "3.5 × 4.5 cm at 200 dpi".'),
                  ('Save it', 'Add a KB limit if the form has one, and the result is compressed to fit with %d dpi still written in.' % dpi)]
    d['related'] = ['%d-dpi-converter' % k for k in DPI_PAGES if k != dpi] + ['change-dpi', 'resize-image', 'passport-photo']
    return d


PORTAL_PAGES = [
    {'slug': 'pan-card-photo-signature-size', 'group': 'image', 'parent': 'compress-image', 'preset': {'kb': 30},
     'name': 'PAN Card Photo & Signature Size',
     'title': 'PAN Card Photo & Signature Size \u2014 213\u00d7213 px, under 30 KB (NSDL & UTIITSL)',
     'h1': 'PAN card photo & signature size maker',
     'desc': 'Make a PAN card photo (213\u00d7213 px, 300 DPI, under 30 KB) and signature (400\u00d7200 px) for the Protean (NSDL) and UTIITSL portals. Free, in your browser, nothing uploaded.',
     'intro': ('Both PAN portals reject files that miss their size checks. On UTIITSL the photo must be 213 \u00d7 213 pixels at 300 DPI and '
               'at most 30 KB, and the signature 400 \u00d7 200 pixels and at most 60 KB. Protean (NSDL) allows up to 50 KB on its e-Sign route, '
               'but its DSC route is stricter \u2014 photo at most 20 KB, signature at most 10 KB, at 200 DPI. The compressor above is set to '
               '30 KB, which passes UTIITSL and Protean e-Sign; if you apply through Protean with a DSC, type 20 into the target for the photo '
               'and 10 for the signature instead. ' + NOTHING),
     'steps': [('Add the photo', 'A recent colour photo facing the camera on a white or light background. JPG, PNG, WebP and HEIC all work.'),
               ('Check the target', '30 KB is filled in \u2014 right for UTIITSL and Protean e-Sign. For a Protean DSC application, change the target to 20 KB for the photo or 10 KB for the signature.'),
               ('Crop and save', 'Crop the photo square (213 \u00d7 213 px) and download. Then do the signature the same way: black ink on plain white paper, cropped wide (400 \u00d7 200 px).')],
     'faq': [('What is the PAN card photo size for UTIITSL?', '213 \u00d7 213 pixels at 300 DPI, JPG, at most 30 KB. The signature is 400 \u00d7 200 pixels and at most 60 KB. These are the limits in UTIITSL\u2019s published upload guidelines, and its form rejects anything larger.'),
             ('What is the PAN photo size on Protean (NSDL)?', 'Protean\u2019s e-Sign guide allows up to 50 KB for both photo and signature (photo 2.5 \u00d7 3.5 cm). Its DSC route is stricter: photo at most 20 KB and signature at most 10 KB at 200 DPI. A photo made at 20 KB passes every route, so when in doubt, make it at 20 KB.'),
             ('Why was my PAN photo rejected?', 'Usually one of three things: the file is over the portal\u2019s KB limit, the photo is not the pixel size the portal expects (213 \u00d7 213 on UTIITSL), or the DPI in the file header is not what the guide states. Make the file on this page, then check its size before uploading.'),
             ('Can I use a phone photo?', 'Yes. Take it in daylight against a plain white wall, keep the face straight and centred, and compress it here. Do not use a selfie with a tilted head or a busy background \u2014 PAN photos are matched against records later.')],
     'related': ['epfo-passbook-pdf', 'driving-licence-photo-signature', 'passport-photo-india', 'compress-image', 'passport-photo', 'change-dpi']},
    {'slug': 'epfo-passbook-pdf', 'group': 'pdf', 'parent': 'compress-pdf', 'preset': {'kb': 500},
     'name': 'EPFO Passbook PDF (under 500 KB)',
     'title': 'EPFO Claim PDF under 500 KB \u2014 Passbook & Cancelled Cheque Compressor',
     'h1': 'EPFO passbook PDF compressor (under 500 KB)',
     'desc': 'Compress the bank passbook or cancelled cheque PDF for an EPFO online claim (Form 19, 10C, 31) to under 500 KB, as the Unified Member Portal requires. Free, nothing uploaded.',
     'intro': ('For an online claim on the EPFO Unified Member Portal \u2014 Form 19 (final settlement), Form 10C (pension withdrawal) or '
               'Form 31 (advance) \u2014 you upload a scanned copy of your bank passbook\u2019s first page or a cancelled cheque as a PDF of '
               'at most 500 KB. The compressor above is already set to 500 KB. Your name, account number and IFSC code must stay readable '
               'after compression, because the claim is verified from this file. ' + NOTHING),
     'steps': [('Add the PDF', 'The scanned passbook first page or cancelled cheque. If you only have a photo of it, use our Images to PDF tool first, then come back here.'),
               ('Compress to 500 KB', '500 KB is already filled in as the target. The Light mode keeps text sharp while it shrinks the scans inside.'),
               ('Check, then upload', 'Open the result and zoom into the account number and IFSC \u2014 if you can read them, the EPFO verifier can too. Then upload it on the portal.')],
     'faq': [('What is the EPFO claim document size limit?', 'The Unified Member Portal asks for the bank passbook or cancelled cheque as a PDF of at most 500 KB for online claims (Form 19, 10C and 31). Some older claim routes and joint-declaration uploads allow up to 1 MB, but 500 KB passes everywhere.'),
             ('Passbook or cancelled cheque \u2014 which should I upload?', 'Either works: the first page of the bank passbook (with your name, account number and IFSC printed) or a cancelled cheque with the same details printed. A cheque with nothing printed on it is a common reason for claim rejection.'),
             ('My scan is a JPG, not a PDF. What do I do?', 'EPFO claim uploads ask for PDF. Convert the photo with our Images to PDF tool, then compress the PDF here to under 500 KB and upload that.'),
             ('Why was my EPFO claim rejected?', 'The most common reasons are an unreadable passbook scan, a name that does not match the UAN record, and a file over the size limit. Fix the size here, and check the name spelling against your UAN profile before resubmitting.')],
     'related': ['pan-card-photo-signature-size', 'compress-pdf-to-500kb', 'images-to-pdf', 'compress-pdf', 'merge-pdf', 'scholarship-photo-documents']},
    {'slug': 'driving-licence-photo-signature', 'group': 'image', 'parent': 'compress-image', 'preset': {'kb': 20},
     'name': 'Driving Licence Photo & Signature (Sarathi)',
     'title': 'Driving Licence Photo & Signature Size \u2014 Sarathi Parivahan (420\u00d7525 px, 10\u201320 KB)',
     'h1': 'Driving licence photo & signature maker (Sarathi)',
     'desc': 'Make the Sarathi Parivahan photo (420\u00d7525 px, 10\u201320 KB) and signature (256\u00d764 px, 10\u201320 KB) for a learner\u2019s or driving licence application. Free, nothing uploaded.',
     'intro': ('Sarathi\u2019s own upload guideline \u2014 \u201cPhoto and Signature Scan & Upload Process\u201d on parivahan.gov.in \u2014 asks for a '
               'recent colour photo of 35 \u00d7 45 mm, at least 420 \u00d7 525 pixels, as a JPG between 10 and 20 KB, scanned at 300 DPI on a '
               'light background. The signature is 256 \u00d7 64 pixels, also 10\u201320 KB, signed in black ink on white paper. The compressor '
               'above is set to 20 KB; crop the photo tall (420 \u00d7 525) and the signature wide (256 \u00d7 64). Some states take the photo at '
               'the RTO instead \u2014 if your state does, the portal will not show you an upload step. ' + NOTHING),
     'steps': [('Add the photo', 'A colour photo from the last 6 months, facing the camera, on a light background. JPG, PNG, WebP and HEIC all work.'),
               ('Crop to the Sarathi frame', 'Crop the photo to 420 \u00d7 525 pixels (35 \u00d7 45 mm) and keep the target at 20 KB \u2014 the result lands inside the 10\u201320 KB window.'),
               ('Do the signature too', 'Sign in black ink on plain white paper, photograph it, crop to 256 \u00d7 64 pixels and compress to under 20 KB the same way.')],
     'faq': [('What is the photo size for a driving licence on Sarathi?', '35 \u00d7 45 mm, at least 420 \u00d7 525 pixels, JPG between 10 KB and 20 KB, in colour on a light background, taken within the last 6 months \u2014 from Sarathi\u2019s official Photo and Signature Scan & Upload Process guideline.'),
             ('What is the signature size for Sarathi?', '256 \u00d7 64 pixels, JPG between 10 KB and 20 KB. Sign with a black pen on plain white paper and scan or photograph it straight, without shadows.'),
             ('The portal for my state has no photo upload. Why?', 'In some states the photo and signature are captured at the RTO during your visit, so the online form skips the upload. The application itself is still filed online on Sarathi.'),
             ('My photo is under 10 KB. Is that a problem?', 'Sarathi\u2019s window is 10\u201320 KB, so a file under 10 KB can also be refused. If your result comes out under 10 KB, export it at a higher quality or larger pixel size so it lands inside the window.')],
     'related': ['pan-card-photo-signature-size', 'passport-photo-india', 'passport-photo', 'compress-image-to-20kb', 'compress-image', 'resize-image']},
    {'slug': 'passport-photo-india', 'group': 'image', 'parent': 'passport-photo',
     'name': 'Passport Photo (India / Passport Seva)',
     'title': 'Indian Passport Photo Maker \u2014 2\u00d72 inch, White Background (Passport Seva Spec)',
     'h1': 'Indian passport photo maker (2 \u00d7 2 inch)',
     'desc': 'Make an Indian passport photo to the MEA specification: 2\u00d72 inch (51\u00d751 mm), white background, digital file 20\u2013100 KB, 200\u2013300 DPI. Free, in your browser, nothing uploaded.',
     'intro': ('The Ministry of External Affairs photograph specification for Indian passports: colour, 2 inch \u00d7 2 inch (51 \u00d7 51 mm), '
               'plain white or off-white background, full face front view with eyes open. The digital file should be between 20 KB and '
               '100 KB, between 350 \u00d7 350 and 1000 \u00d7 1000 pixels, at 200\u2013300 DPI. In the tool above, choose the '
               '\u201c2\u00d72 in (51\u00d751 mm)\u201d size \u2014 it is the square frame in the size list \u2014 and the sheet option prints copies '
               'for your Passport Seva Kendra visit. ' + NOTHING),
     'steps': [('Add a straight-on photo', 'Face the camera in daylight with a plain white wall behind you. No glasses, no cap, no shadow on the face.'),
               ('Pick the 2 \u00d7 2 inch size', 'Choose \u201c2\u00d72 in (51\u00d751 mm)\u201d in the size list and 300 DPI. Centre the head so the face fills most of the square, chin to crown.'),
               ('Save the file and the sheet', 'Download the single photo for any online upload (keep it between 20 KB and 100 KB) and the 4\u00d76 sheet to print copies for the PSK.')],
     'faq': [('What is the Indian passport photo size?', '2 inch \u00d7 2 inch (51 \u00d7 51 mm), in colour, on a plain white background \u2014 the MEA photograph specification used by Passport Seva. It is a square photo, not the 35 \u00d7 45 mm rectangle most exam forms use.'),
             ('What file size and resolution should the digital photo be?', 'Between 20 KB and 100 KB, with the picture between 350 \u00d7 350 and 1000 \u00d7 1000 pixels and a DPI between 200 and 300, as per the MEA specification. The tool above at 300 DPI and 51 mm lands at 602 \u00d7 602 pixels, inside that window.'),
             ('Can I wear glasses in the passport photo?', 'No. The specification expects the eyes clearly visible, and Passport Seva does not accept photos with spectacles. Head coverings are allowed only for religious reasons, with the full face visible.'),
             ('Do I upload the photo online or carry prints?', 'For most fresh applications the photo is captured or taken at the Passport Seva Kendra, and you carry printed 2 \u00d7 2 inch copies. Where an online upload is asked, use the digital file made here within the 20\u2013100 KB window.')],
     'related': ['driving-licence-photo-signature', 'pan-card-photo-signature-size', 'passport-photo', 'compress-image-to-100kb', 'change-dpi', '300-dpi-converter']},
    {'slug': 'scholarship-photo-documents', 'group': 'image', 'parent': 'compress-image', 'preset': {'kb': 20},
     'name': 'Scholarship Photo & Documents (UP / NSP)',
     'title': 'Scholarship Photo Size \u2014 UP Scholarship (under 20 KB) & NSP Documents (under 200 KB)',
     'h1': 'Scholarship photo & document resizer (UP + NSP)',
     'desc': 'Make the UP Scholarship photo (JPG, at most 20 KB) and keep NSP documents under 200 KB each. Free, in your browser, nothing uploaded.',
     'intro': ('Two portals, two different checks. On the UP Scholarship portal (scholarship.up.gov.in) the student\u2019s photograph must '
               'be a JPG of at most 20 KB \u2014 you upload it after logging in again once the form is filled. On the National Scholarship '
               'Portal (scholarships.gov.in), the uploaded documents \u2014 marksheet, income and caste certificates, bank passbook \u2014 must '
               'be PDF or JPEG and readable; the scheme FAQs and manuals put each document at not more than 200 KB. The compressor above '
               'is set to 20 KB for the photo; for documents, make each file with the PDF tools linked below and keep it under 200 KB. ' + NOTHING),
     'steps': [('Add the photo', 'A recent passport-style photo, face straight and clear. JPG, PNG, WebP and HEIC all work.'),
               ('Compress to 20 KB', '20 KB is already filled in \u2014 the UP Scholarship limit, and safely inside every NSP photo limit too.'),
               ('Upload after re-login', 'On the UP portal, log out and log in again, then upload the photo. For NSP documents, prepare each certificate as a readable PDF or JPG under 200 KB.')],
     'faq': [('What is the photo size for UP Scholarship?', 'A JPG photograph of at most 20 KB, uploaded on scholarship.up.gov.in after you log out and log in again following the form fill. Keep the face clear and the background plain \u2014 the institute verifies this photo.'),
             ('What is the document size limit on NSP?', 'Each uploaded document should be a PDF or JPEG that is clearly readable; NSP scheme FAQs and the user manual state not more than 200 KB per document. Some schemes show a higher window on the live form, but a file under 200 KB is accepted everywhere.'),
             ('Which documents does NSP ask for?', 'It depends on the scheme, but usually: previous year\u2019s marksheet, income certificate, caste/category certificate if applicable, bank passbook first page, and a bonafide certificate from your institute. Each one is a separate upload with its own size check.'),
             ('My certificate scan is over 200 KB. What do I do?', 'If it is a PDF, run it through our Compress PDF tool set to 200 KB. If it is a photo of the certificate, use Images to PDF and then compress \u2014 and check the result is still readable before uploading, because NSP rejects unreadable documents.')],
     'related': ['epfo-passbook-pdf', 'compress-pdf-to-200kb', 'images-to-pdf', 'compress-image-to-20kb', 'compress-image', 'pan-card-photo-signature-size']},
]


FIX_PAGES = [
    {'slug': 'photo-3-5-x-4-5-cm', 'group': 'image', 'parent': 'passport-photo',
     'name': '3.5 cm \u00d7 4.5 cm Photo (Error Fix)',
     'title': 'Photo Rejected? Make a 3.5 cm \u00d7 4.5 cm Photo \u2014 413\u00d7531 px at 300 DPI',
     'h1': '\u201cPhoto must be 3.5 cm \u00d7 4.5 cm\u201d \u2014 fix it here',
     'desc': 'Fix the \u201cphoto size should be 3.5 cm x 4.5 cm\u201d error: make a 3.5\u00d74.5 cm photo (413\u00d7531 px at 300 DPI, 276\u00d7354 px at 200 DPI) in JPG, inside your form\u2019s KB limit. Free, nothing uploaded.',
     'intro': ('That error only means the portal measured your photo and it was not 3.5 cm wide and 4.5 cm tall at the resolution it '
               'expects. In pixels that size is 413 \u00d7 531 at 300 DPI, or 276 \u00d7 354 at 200 DPI \u2014 most Indian forms work at one of '
               'those two. The maker above is already set to 35 \u00d7 45 mm: add your photo, centre the face, pick the DPI your form states, '
               'and set the KB limit the form gives (SSC-style forms usually want the photo inside 20\u201350 KB). ' + NOTHING),
     'steps': [('Add your photo', 'Any recent photo with the face straight and clear. JPG, PNG, WebP and HEIC all work.'),
               ('Size: 35 \u00d7 45 mm is already chosen', 'That is the 3.5 \u00d7 4.5 cm frame. Pick 300 DPI unless your form says 200 DPI, and type the form\u2019s KB limit into the maximum file size box.'),
               ('Download and re-upload', 'The result is a JPG of exactly 3.5 \u00d7 4.5 cm at the DPI you picked. Upload it in place of the rejected file.')],
     'faq': [('How many pixels is 3.5 cm \u00d7 4.5 cm?', 'At 300 DPI it is 413 \u00d7 531 pixels; at 200 DPI it is 276 \u00d7 354 pixels. Centimetres only become pixels through a DPI, which is why the same photo can pass on one portal and fail on another \u2014 match the DPI your form states.'),
             ('Meri photo baar-baar reject kyun ho rahi hai?', 'Teen wajah aam hain: photo ka frame 3.5 \u00d7 4.5 cm nahi hai, file form ki KB limit se badi hai, ya DPI form wali nahi hai. Is page par teeno ek saath set ho jate hain \u2014 size 35 \u00d7 45 mm, DPI form ke hisaab se, aur KB limit box me form ki limit.'),
             ('Which DPI should I choose, 200 or 300?', 'Jo form bole. Kuch form sirf centimetre likhte hain aur 200 DPI par check karte hain, kuch saaf 300 DPI mangte hain. Agar form kuch na bole, 300 DPI par banao \u2014 413 \u00d7 531 px sabse zyada portals par chalta hai.'),
             ('Photo ke saath KB limit bhi hai. Dono saath ho sakte hain?', 'Haan. Maximum file size box me limit daal do (jaise 50), aur tool 3.5 \u00d7 4.5 cm frame aur DPI barkarar rakhte hue file ko us limit ke andar compress kar dega.')],
     'related': ['passport-photo', 'driving-licence-photo-signature', 'change-dpi', '200-dpi-converter', '300-dpi-converter', 'resize-image']},
    {'slug': 'encrypted-pdf-upload-error', 'group': 'pdf', 'parent': 'compress-pdf',
     'name': 'PDF Encrypted Upload Error (Fix)',
     'title': '\u201cPDF is Encrypted\u201d Upload Error? Re-save the PDF Without Encryption',
     'h1': '\u201cPDF is encrypted\u201d upload error \u2014 fix it here',
     'desc': 'A portal says your PDF is encrypted and refuses the upload? Re-save it here: PDFs protected with an empty password open and save without the encryption flag. Free, nothing uploaded.',
     'intro': ('Most \u201cencrypted\u201d PDFs are not locked with a real password. Scanner apps, bank statements and certificate generators '
               'often save PDFs with an encryption flag whose user password is empty \u2014 the file opens everywhere, but strict government '
               'portals refuse it at upload. The compressor above reads such PDFs and writes them back as a plain PDF, so the flag is gone. '
               'It is honest about the limit, though: if your PDF asks for a password before it opens at all, that password has to be removed '
               'first in the app that made it \u2014 no tool can open a file it cannot read. ' + NOTHING),
     'steps': [('Add the PDF', 'The file the portal refused. If it opens here without asking for a password, it is the empty-password kind and this page can fix it.'),
               ('Re-save it', 'Press the button \u2014 even at a generous size target, the PDF is rewritten page by page and saved without the encryption flag.'),
               ('Upload the new file', 'Use the downloaded copy on the portal. The content is unchanged; only the encryption wrapper is removed.')],
     'faq': [('Why does the portal say my PDF is encrypted when it opens fine?', 'Because the file carries an encryption flag with an empty user password \u2014 common in scanner-app and bank-generated PDFs. Viewers open it silently, but upload checkers test the flag itself and reject the file. Re-saving the PDF here writes it without the flag.'),
             ('Portal par \u201cfile is password protected\u201d aa raha hai. Kya karun?', 'Pehle yahan file daal kar dekho \u2014 agar bina password khul jaye, to naya saved version portal par chal jayega. Agar file khulte hi password mange, to woh asal password hai: jahan se file bani hai (bank app, scanner app) wahan se bina password wali copy nikalo, phir yahan compress karke upload karo.'),
             ('Will re-saving change my document?', 'The pages, text and images stay the same. The PDF\u2019s internal structure is rewritten (that is what removes the flag), and if you also pick a size target the embedded scans are compressed to fit \u2014 check the result once before uploading.'),
             ('Is it safe to do this with a bank statement or certificate?', 'The whole process runs inside your browser on your own device \u2014 the file is never sent to a server, so there is no copy of it anywhere else. That is also why a real open-password cannot be removed here: nothing leaves your device, and the file itself cannot be read without it.')],
     'related': ['epfo-passbook-pdf', 'compress-pdf', 'merge-pdf', 'images-to-pdf', 'compress-pdf-to-500kb', 'photo-3-5-x-4-5-cm']},
]


def all_pages():
    out = []
    by = {t['slug']: t for t in TOOLS}
    for t in TOOLS:
        out.append(t)
        for kb in KB_PAGES.get(t['slug'], []):
            out.append(kb_page(t, kb))
        if t['slug'] == 'change-dpi':
            for dpi in DPI_PAGES:
                out.append(dpi_page(t, dpi))
    for p in PORTAL_PAGES:
        d = dict(by[p['parent']])
        d.update(p)
        out.append(d)
    for p in FIX_PAGES:
        d = dict(by[p['parent']])
        d.update(p)
        out.append(d)
    return out
