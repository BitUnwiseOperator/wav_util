# wav_reader

## A tiny WAV file reader written in Python


@everyone i've been struggling with this all day. I cannot get a way through it which makes sense in all areas. can anyone take a look? the idea is that a wav file in memory should technically be allowed to be fulfilled by anything that implements the Buffer Protocol.

https://docs.python.org/3/c-api/buffer.html

we have to do some checks, but in general we get back a contiguous block of c memory do eff around with. its best to use a context manager when using this, since if any open memoryviews https://docs.python.org/3/c-api/memoryview.html then you have a chance that a crashed/hung program keeps the buffer open, forcing issues for other programs who expect this to be closed/accessible. 


the difficulty is in not knowing whether or not the buffer is a valid WAV file until inspection. WAV files come in  a .WAV file whose spec is pretty easy to interpret.
https://ccrma.stanford.edu/courses/422-winter-2014/projects/WaveFormat/

So at the very least you _have_ to do a few things before you can be sure that the Bytes from the Buffer are in fact valid bytes (which you can then decode and process as normal).

You need to check the header primarily.


Using the example from the above stanford materials
` As an example, here are the opening 72 bytes of a WAVE file with bytes shown as hexadecimal numbers:

52 49 46 46 24 08 00 00 57 41 56 45 66 6d 74 20 10 00 00 00 01 00 02 00 
22 56 00 00 88 58 01 00 04 00 10 00 64 61 74 61 00 08 00 00 00 00 00 00 
24 17 1e f3 3c 13 3c 14 16 f9 18 f9 34 e7 23 a6 3c f2 24 f2 11 ce 1a 0d 
`

you have do unfortunately check endianness cause people are dumb and dumb.


So in that example file, the first 4 bytes tell you in Big Endian (which means that you stack the bytes in order rather than reverse order)

0x52494646 =  R I F F cause

52 => (5*16)+2 = Decimal 82 which is R , and so on and so fort.
Hex to Decimal is

every number from the right gets multiplied by 16^n power where n is the place.

so its (5*16 ** 1) + 2**16*0 technically.

The main thing is how do
