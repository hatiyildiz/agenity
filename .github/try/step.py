"""step.py <image:tag>: prints the script of the step of release-images.yml that asks the image, as Actions would run it"""
import sys, yaml
w = yaml.safe_load(open('.github/try/release-images.yml.txt'))
step = next(s for s in w['jobs']['build-sign-attest']['steps'] if s['name'].startswith('Ask whether'))
run = step['run'].replace('${{ steps.build.outputs.image-with-tag }}', sys.argv[1])
assert '${{' not in run, run
print(run)
