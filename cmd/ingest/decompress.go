package ingest

import (
  "bufio"
  "bytes"
  "compress/bzip2"
  "io"
  "log"
  "os"
  "runtime"
  "strconv"
  "strings"
)

const (
  compressedPath   = "data/compressed/enwiki-latest-pages-articles-multistream1.xml-p1p41242.bz2"
  indexPath        = "data/index/enwiki-latest-pages-articles-multistream-index1.txt-p1p41242"
  decompressedPath = "data/decompressed/enwiki-latest-pages-articles-multistream1.xml-p1p41242.xml"
)

func decompress() {
  in, err := os.Open(compressedPath)
  if err != nil {
    log.Fatal(err)
  }
  defer in.Close()

  info, err := in.Stat()
  if err != nil {
    log.Fatal(err)
  }

  // Each stream runs from one offset to the next; the last runs to the end of the file.
  offsets := append(readOffsets(), info.Size())

  out, err := os.Create(decompressedPath)
  if err != nil {
    log.Fatal(err)
  }
  defer out.Close()

  streamCount := len(offsets) - 1
  jobs := make(chan int)
  results := make([]chan []byte, streamCount)
  for i := range results {
    results[i] = make(chan []byte, 1)
  }

  for w := 0; w < runtime.NumCPU(); w++ {
    go func() {
      for i := range jobs {
        section := io.NewSectionReader(in, offsets[i], offsets[i+1]-offsets[i])
        var buf bytes.Buffer
        if _, err := io.Copy(&buf, bzip2.NewReader(section)); err != nil {
          log.Fatal(err)
        }
        results[i] <- buf.Bytes()
      }
    }()
  }

  go func() {
    for i := 0; i < streamCount; i++ {
      jobs <- i
    }
    close(jobs)
  }()

  // Write in order so the output matches the original file.
  for _, result := range results {
    if _, err := out.Write(<-result); err != nil {
      log.Fatal(err)
    }
  }
}

// readOffsets returns the start offset of every stream, beginning with 0 for the XML header.
func readOffsets() []int64 {
  f, err := os.Open(indexPath)
  if err != nil {
    log.Fatal(err)
  }
  defer f.Close()

  offsets := []int64{0}
  scanner := bufio.NewScanner(f)
  for scanner.Scan() {
    // Lines look like "offset:pageid:title", and many pages share one offset.
    field, _, _ := strings.Cut(scanner.Text(), ":")
    offset, err := strconv.ParseInt(field, 10, 64)
    if err != nil {
      log.Fatal(err)
    }
    if offset != offsets[len(offsets)-1] {
      offsets = append(offsets, offset)
    }
  }
  if err := scanner.Err(); err != nil {
    log.Fatal(err)
  }
  return offsets
}
