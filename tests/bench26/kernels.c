/* Open Watcom, small model. DS points to isolated scratch memory. */
#ifdef NARROW
typedef int index_t;
#else
typedef long index_t;
#endif
#define a ((unsigned char *)256)

#if defined(SUM)
long run(long arg) {
    index_t n = arg, i;
    long total = 0;
    for (i=0; i<n; i++) total = total+i+i+1;
    return total;
}
#elif defined(CALLS)
static index_t odd(index_t i) { return i*2+1; }
static long accumulate(index_t n) {
    index_t i;
    long total = 0;
    for (i=0; i<n; i++) total += odd(i);
    return total;
}
static long difference(long x, long y) { return x-y; }
long run(long arg) { return difference(accumulate(arg),arg); }
#elif defined(SIEVE)
long run(long arg) {
    index_t n = arg, i, j;
    long count = 0;
    for (i=2; i<n; i++) a[i] = 0;
    for (i=2; i<n; i++) {
        if (!a[i]) {
            count++;
            for (j=i+i; j<n; j+=i) a[j] = 1;
        }
    }
    return count;
}
#elif defined(SORT)
long run(long arg) {
    index_t n = arg, i, j, x;
    long sum = 0;
    a[0] = 0;
    for (i=0; i<n; i++) a[1+i] = n-i;
    for (i=2; i<=n; i++) {
        x = a[i];
        for (j=i; a[j-1]>x; j--) a[j] = a[j-1];
        a[j] = x;
    }
    for (i=1; i<=n; i++) sum += i*a[i];
    return sum;
}
#endif
