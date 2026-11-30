import requests
import time
import hashlib
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
import asyncio
import aiohttp

def download_url(url):
    """
    Download a single URL and return status code.
    
    This is the basic building block for all other approaches.
    """
    try:
        response = requests.get(url, timeout=5)
        return response.status_code
    except Exception as e:
        print(f"Error downloading {url}: {e}")
        return None

def download_sequential(urls):
    """
    Download all URLs one at a time (sequentially).

    This is slow: each URL blocks until it completes.
    10 URLs 1 second each = 10 seconds total
    """
    results = []
    for url in urls:
        status = download_url(url)
        results.append(status)
    return results

def measure_sequential_io():
    """
    Time how long sequential downloads take.
    
    Using httpbin.org/delay/1 to simulate 1-second network latency.
    """
    urls = ["https://httpbin.org/delay/1"] * 10  # 10 URLs with 1s delay each
    
    start = time.perf_counter()
    results = download_sequential(urls)
    io_time = time.perf_counter() - start
    
    print(f"Sequential I/O: {len(results)} URLs downloaded in {io_time:.2f}s")
    return io_time, results


def compute_checksum(data_id):
    """
    Compute SHA256 checksum of large data (simulates CPU work).
    
    Each call takes ~1 second of pure CPU computation.
    """
    # Simulate a 100MB file by hashing a large string repeatedly
    data = b"x" * 10_000_000  # 10MB of data
    hasher = hashlib.sha256()
    
    for _ in range(10):  # Hash it 10 times to simulate heavy work
        hasher.update(data)
    
    return hasher.hexdigest()



def compute_sequential(num_files=10):
    """
    Compute checksums for all files sequentially.
    
    This blocks on each computation.
    10 files × 1 second each = 10 seconds total
    """
    results = []
    for i in range(num_files):
        checksum = compute_checksum(i)
        results.append(checksum)
    return results

def baseline_summary():
    """
    Establish baseline measurements.
    
    Measure I/O and CPU separately to understand what we're optimizing.
    These times will be compared against threaded/async/multiprocess versions.
    """
    print("\n" + "=" * 60)
    print("PART 1: SEQUENTIAL BASELINE")
    print("=" * 60)
    
    # Measure I/O time
    io_time, _ = measure_sequential_io()
    
    # Measure CPU time
    print("\nSequential CPU: Computing checksums...")
    start = time.perf_counter()
    results = compute_sequential(10)
    cpu_time = time.perf_counter() - start
    print(f"Sequential CPU: 10 files processed in {cpu_time:.2f}s")
    
    baseline = {
        'io_time': io_time,
        'cpu_time': cpu_time,
        'total': io_time + cpu_time
    }

    print(f"\nBaseline Summary:")
    print(f"  I/O:    {baseline['io_time']:.2f}s")
    print(f"  CPU:    {baseline['cpu_time']:.2f}s")
    print(f"  Total:  {baseline['total']:.2f}s")
    
    return baseline

current_base_line = baseline_summary()

def create_thread_pool(max_workers = 5):
    """
    Set up a thread pool with worker threads.
    
    ThreadPoolExecutor manages a pool of 5 worker threads.
    Tasks are distributed to available workers.
    """
    return ThreadPoolExecutor(max_workers)

def download_threaded(urls, max_workers = None):
    results =[]

    with create_thread_pool(max_workers) as executer:
        features = [executer.submit(download_url, url) for url in urls]

        for feature in as_completed(features):
            result = feature.result
            results.append(result)

        return results

def measure_threaded_io():
    """
    Time threaded I/O and compare to baseline.
    
    With 5 worker threads, we download 5 URLs in parallel.
    10 URLs × 1s each, parallel 5: ~2 seconds (5x speedup)
    """
    urls = ["https://httpbin.org/delay/1"] * 10
    
    start = time.perf_counter()
    results = download_threaded(urls, max_workers=5)
    threaded_io = time.perf_counter() - start
    
    print(f"Threaded I/O: {len(results)} URLs downloaded in {threaded_io:.2f}s")
    return threaded_io

def compute_threaded (num_files = 10):

    results =[]
    with ThreadPoolExecutor(max_workers=4) as executer:
        features = [executer.submit(compute_checksum, i) for i in range(num_files)]

        for feature in as_completed(features):
            result = feature.result()
            results.append(result)

    return results

def threading_analysis(baseline):
    """
    Compare threading results and analyze the GIL effect.
    
    Key observations:
    - I/O is fast (5x faster) because threads wait for network
    - CPU is NOT faster because GIL blocks all other threads
    """
    print("\n" + "=" * 60)
    print("PART 2: THREADING APPROACH")
    print("=" * 60)
    
    # Measure I/O with threading
    io_time = measure_threaded_io()
    io_speedup = baseline['io_time'] / io_time
    
    # Measure CPU with threading
    print("\nThreaded CPU: Computing checksums...")
    start = time.perf_counter()
    results = compute_threaded(10)
    cpu_time = time.perf_counter() - start
    print(f"Threaded CPU: 10 files processed in {cpu_time:.2f}s")
    cpu_speedup = baseline['cpu_time'] / cpu_time if cpu_time > 0 else 1.0
    
    threading_results = {
        'io_time': io_time,
        'cpu_time': cpu_time,
        'total': io_time + cpu_time,
        'io_speedup': io_speedup,
        'cpu_speedup': cpu_speedup
    }
    
    print(f"\nThreading Results:")
    print(f"  I/O:    {io_time:.2f}s ({io_speedup:.1f}x faster)")
    print(f"  CPU:    {cpu_time:.2f}s ({cpu_speedup:.1f}x faster)")
    print(f"  Total:  {threading_results['total']:.2f}s")
    print(f"\n⚠️  CPU time didn't improve! This is the GIL (Global Interpreter Lock) effect.")
    print(f"    Python only lets one thread execute bytecode at a time.")
    print(f"    For CPU-bound work, use multiprocessing instead!")
    
    return threading_results

threading_analysis(current_base_line)


async def download_url_async(session, url):
    """
    Async function to download a single URL.
    
    The `await` keyword suspends this function until network responds.
    While waiting, event loop can run other tasks.
    """
    try:
        async with session.get(url, timeout=5) as response:
            return response.status
    except Exception as e:
        print(f"Error downloading {url}: {e}")
        return None


async def download_async_gather(urls):
    async with aiohttp.ClientSession() as session:
        tasks = [download_url_async(session, url) for url in urls]
        results = await asyncio.gather(*tasks)
    
    return results

def measure_async_io():
    """
    Time async I/O and compare to baseline.
    
    asyncio.run() starts the event loop and runs our async function.
    Performance should be similar to threading (~2s for 10 URLs).
    """
    urls = ["https://httpbin.org/delay/1"] * 10
    
    start = time.perf_counter()
    results = asyncio.run(download_async_gather(urls))
    async_io = time.perf_counter() - start
    
    print(f"Async I/O: {len(results)} URLs downloaded in {async_io:.2f}s")
    return async_io


async def compute_checksum_async(data_id):
    return compute_checksum(data_id)

async def compute_async_gather(num_files=10):
    """
    Run CPU tasks asynchronously (but this won't help).
    """
    tasks = [compute_checksum_async(i) for i in range(num_files)]
    results = await asyncio.gather(*tasks)
    return results

def async_analysis(baseline):
    """
    Compare async results and create decision guide.
    
    Key observations:
    - I/O is fast (efficient single-threaded event loop)
    - CPU is NOT faster (async is only for I/O)
    """
    print("\n" + "=" * 60)
    print("PART 4: ASYNC/AWAIT APPROACH")
    print("=" * 60)
    
    # Measure I/O with async
    io_time = measure_async_io()
    io_speedup = baseline['io_time'] / io_time
    
    # Measure CPU with async (won't help)
    print("\nAsync CPU: Computing checksums...")
    start = time.perf_counter()
    results = asyncio.run(compute_async_gather(10))
    cpu_time = time.perf_counter() - start
    print(f"Async CPU: 10 files processed in {cpu_time:.2f}s")
    cpu_speedup = baseline['cpu_time'] / cpu_time if cpu_time > 0 else 1.0
    
    async_results = {
        'io_time': io_time,
        'cpu_time': cpu_time,
        'total': io_time + cpu_time,
        'io_speedup': io_speedup,
        'cpu_speedup': cpu_speedup
    }
    
    print(f"\nAsync Results:")
    print(f"  I/O:    {io_time:.2f}s ({io_speedup:.1f}x faster)")
    print(f"  CPU:    {cpu_time:.2f}s ({cpu_speedup:.1f}x faster)")
    print(f"  Total:  {async_results['total']:.2f}s")
    print(f"\n✓ I/O is fast and efficient (single thread, event loop).")
    print(f"⚠️  CPU time didn't improve (async not for CPU work).")
    print(f"    Async is for I/O-heavy workloads only!")
    
    return async_results


import json
from datetime import datetime

def save_results(baseline, threading_results, multiprocess_results, async_results):
    """
    Save results to JSON file for later analysis.
    """
    report = {
        'timestamp': datetime.utcnow().isoformat(),
        'sequential': baseline,
        'threading': threading_results,
        'multiprocessing': multiprocess_results,
        'async': async_results,
        'recommendations': {
            'io_bound': 'Async > Threading > Multiprocessing',
            'cpu_bound': 'Multiprocessing > Threading ≈ Sequential',
            'mixed': 'Async + Multiprocessing or Multiprocessing alone'
        }
    }
    
    with open('exercise3_results.json', 'w') as f:
        json.dump(report, f, indent=2)
    
    print("\n✓ Results saved to exercise3_results.json")

def download_multiprocess(urls, max_workers=4):
    """
    Download URLs using separate processes.
    
    This will be SLOWER than threading for I/O.
    Process overhead > thread overhead for simple I/O tasks.
    """
    results = []
    
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(download_url, url) for url in urls]
        
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
    
    return results

def compute_multiprocess(num_files=10):
    """
    Compute checksums in parallel using processes.
    
    This is FASTER than threading for CPU work.
    Each process runs on different CPU core without GIL!
    """
    results = []
    
    with ProcessPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(compute_checksum, i) for i in range(num_files)]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
    
    return results


def multiprocessing_analysis(baseline):
    """
    Multiprocessing excels at CPU-bound, slower for I/O.
    
    Key observations:
    - I/O is slower (process overhead > thread overhead)
    - CPU is fast (true parallelism, no GIL)
    """
    print("\n" + "=" * 60)
    print("PART 3: MULTIPROCESSING APPROACH")
    print("=" * 60)
    
    # Measure I/O with multiprocessing
    print("Multiprocess I/O: Downloading URLs...")
    urls = ["https://httpbin.org/delay/1"] * 10
    start = time.perf_counter()
    results = download_multiprocess(urls, max_workers=4)
    io_time = time.perf_counter() - start
    print(f"Multiprocess I/O: {len(results)} URLs downloaded in {io_time:.2f}s")
    io_speedup = baseline['io_time'] / io_time
    
    # Measure CPU with multiprocessing
    print("\nMultiprocess CPU: Computing checksums...")
    start = time.perf_counter()
    results = compute_multiprocess(10)
    cpu_time = time.perf_counter() - start
    print(f"Multiprocess CPU: 10 files processed in {cpu_time:.2f}s")
    cpu_speedup = baseline['cpu_time'] / cpu_time
    
    multiprocess_results = {
        'io_time': io_time,
        'cpu_time': cpu_time,
        'total': io_time + cpu_time,
        'io_speedup': io_speedup,
        'cpu_speedup': cpu_speedup
    }
    
    print(f"\nMultiprocessing Results:")
    print(f"  I/O:    {io_time:.2f}s ({io_speedup:.1f}x faster)")
    print(f"  CPU:    {cpu_time:.2f}s ({cpu_speedup:.1f}x faster)")
    print(f"  Total:  {multiprocess_results['total']:.2f}s")
    print(f"\n✓ CPU is FAST (no GIL limitation)!")
    print(f"⚠️  I/O is SLOWER (process overhead not worth it for simple I/O).")
    print(f"    Use multiprocessing for CPU-bound work only.")
    
    return multiprocess_results

def final_comparison(baseline, threading_results, multiprocess_results, async_results):
    """
    Create comprehensive comparison table and recommendations.
    """
    print("\n" + "=" * 60)
    print("FINAL COMPARISON & RECOMMENDATIONS")
    print("=" * 60)
    
    print("\nPerformance Table (in seconds):")
    print("-" * 80)
    print(f"{'Approach':<20} {'I/O Time':<15} {'CPU Time':<15} {'Total':<15}")
    print("-" * 80)
    print(f"{'Sequential':<20} {baseline['io_time']:<15.2f} {baseline['cpu_time']:<15.2f} {baseline['total']:<15.2f}")
    print(f"{'Threading':<20} {threading_results['io_time']:<15.2f} {threading_results['cpu_time']:<15.2f} {threading_results['total']:<15.2f}")
    print(f"{'Multiprocessing':<20} {multiprocess_results['io_time']:<15.2f} {multiprocess_results['cpu_time']:<15.2f} {multiprocess_results['total']:<15.2f}")
    print(f"{'Async/Await':<20} {async_results['io_time']:<15.2f} {async_results['cpu_time']:<15.2f} {async_results['total']:<15.2f}")
    print("-" * 80)
    
    print("\nSpeedup Comparison (vs Sequential):")
    print("-" * 80)
    print(f"{'Approach':<20} {'I/O Speedup':<15} {'CPU Speedup':<15} {'Overall':<15}")
    print("-" * 80)
    print(f"{'Sequential':<20} {'1.0x':<15} {'1.0x':<15} {'1.0x':<15}")
    print(f"{'Threading':<20} {f'{threading_results["io_speedup"]:.1f}x':<15} {f'{threading_results["cpu_speedup"]:.1f}x':<15} {f'{baseline["total"] / threading_results["total"]:.1f}x':<15}")
    print(f"{'Multiprocessing':<20} {f'{multiprocess_results["io_speedup"]:.1f}x':<15} {f'{multiprocess_results["cpu_speedup"]:.1f}x':<15} {f'{baseline["total"] / multiprocess_results["total"]:.1f}x':<15}")
    print(f"{'Async/Await':<20} {f'{async_results["io_speedup"]:.1f}x':<15} {f'{async_results["cpu_speedup"]:.1f}x':<15} {f'{baseline["total"] / async_results["total"]:.1f}x':<15}")
    print("-" * 80)
    
    print("\nRecommendations:")
    print("-" * 80)
    print("\n✓ For I/O-bound workloads (network, file I/O):")
    print("  BEST:   Async/Await (lowest overhead, highest throughput)")
    print("  GOOD:   Threading (simpler, works well)")
    print("  AVOID:  Multiprocessing (overhead not worth it)")
    
    print("\n✓ For CPU-bound workloads (heavy computation):")
    print("  BEST:   Multiprocessing (true parallelism, no GIL)")
    print("  AVOID:  Threading (GIL blocks everything)")
    print("  AVOID:  Async (doesn't help CPU work)")
    
    print("\n✓ For mixed workloads (both I/O and CPU):")
    print("  OPTION 1: Async for I/O + Multiprocessing for CPU")
    print("  OPTION 2: Multiprocessing if CPU dominates")
    print("  OPTION 3: Threading if I/O dominates and CPU is light")
    
    print("\n✓ Decision Tree:")
    print("  1. Is it I/O-bound?")
    print("     YES → Is it network-heavy? YES → Use Async")
    print("     YES → Is it mixed I/O? → Use Threading")
    print("     NO  → Is it CPU-bound? YES → Use Multiprocessing")
    print("     NO  → Use Sequential (no concurrency benefit)")



def main():
    """Execute all parts of the exercise."""
    print("\n" + "=" * 60)
    print("EXERCISE 3: CONCURRENCY & PARALLELISM")
    print("=" * 60)
    
    # Part 1: Baseline
    baseline = baseline_summary()
    
    # Part 2: Threading
    threading_results = threading_analysis(baseline)
    
    # Part 3: Multiprocessing
    multiprocess_results = multiprocessing_analysis(baseline)
    
    # Part 4: Async
    async_results = async_analysis(baseline)
    
    # Comparison
    final_comparison(baseline, threading_results, multiprocess_results, async_results)
    
    # Save
    save_results(baseline, threading_results, multiprocess_results, async_results)
    
    print("\n✓ Exercise 3 Complete!")


if __name__ == '__main__':
    main()
