# ImageMagick 7 (`magick`) with the JPEG and WebP coders; PNG is built in.
FROM alpine:3.20
RUN apk add --no-cache imagemagick imagemagick-jpeg imagemagick-webp && mkdir -p /work
COPY assets/logo.png /assets/logo.png
