"""Conservative, bounded multi-scale appearance search for a selected object."""

import cv2
import numpy as np


class Reacquirer:
    def __init__(self):
        self.reset()

    def reset(self):
        self.template = None
        self.reference_size = None
        self.candidate = None
        self.hits = 0
        self.score = None
        self.reason = 'not_selected'
        self.last_search = -float('inf')
        self.count = 0

    def remember(self, frame, box):
        self.reset()
        x, y, w, h = map(int, box)
        # Search at up to 320 pixels wide, keeping CPU and template size bounded.
        self.factor = min(1., 320 / frame.shape[1])
        small = cv2.resize(frame, None, fx=self.factor, fy=self.factor)
        x, y, w, h = [int(v*self.factor) for v in (x, y, w, h)]
        patch = small[y:y+h, x:x+w]
        if min(w, h) < 8 or patch.size == 0 or float(np.std(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY))) < 8:
            self.reason = 'insufficient_texture'
            return
        self.template = patch.copy()
        self.reference_size = frame.shape[:2]
        self.reason = 'ready'

    def search(self, frame, now):
        if self.template is None:
            return None
        if frame.shape[:2] != self.reference_size:
            self.reason = 'resolution_changed'
            self.candidate, self.hits, self.score = None, 0, None
            return None
        if now - self.last_search < .35:
            return None
        self.last_search = now
        small = cv2.resize(frame, None, fx=self.factor, fy=self.factor)
        candidates = []
        th, tw = self.template.shape[:2]
        for scale in (.8, 1., 1.2):
            w, h = max(8, round(tw*scale)), max(8, round(th*scale))
            if w > small.shape[1] or h > small.shape[0]:
                continue
            template = cv2.resize(self.template, (w, h))
            response = cv2.matchTemplate(small, template, cv2.TM_CCOEFF_NORMED)
            # Extract independent locations, suppressing neighbouring peaks.
            for _ in range(2):
                _, score, _, (x, y) = cv2.minMaxLoc(response)
                if not np.isfinite(score):
                    continue
                candidates.append((float(score), (x, y, w, h)))
                response[max(0,y-h//2):y+h//2+1, max(0,x-w//2):x+w//2+1] = -1
        candidates.sort(reverse=True)
        if not candidates:
            return None
        score, box = candidates[0]
        x, y, w, h = box
        # Peaks at the same object at another scale aren't competing identities.
        competitor = max((s for s, (a,b,c,d) in candidates[1:]
                          if abs(a+c/2-x-w/2) > w*.5 or abs(b+d/2-y-h/2) > h*.5), default=-1.)
        self.score = round(score, 3)
        if score < .82 or score - competitor < .08:
            self.candidate, self.hits = None, 0
            self.reason = 'ambiguous' if score >= .82 else 'no_match'
            return None
        box = tuple(int(v/self.factor) for v in box)
        if self.candidate:
            a,b,c,d = self.candidate
            consistent = abs(box[0]+box[2]/2-a-c/2) < c*.6 and abs(box[1]+box[3]/2-b-d/2) < d*.6
        else:
            consistent = False
        self.hits = self.hits+1 if consistent else 1
        self.candidate = box
        self.reason = 'confirming'
        if self.hits >= 3:
            self.count += 1
            self.reason = 'reacquired'
            self.hits, self.candidate = 0, None
            return box
        return None

    def status(self):
        return {'available': self.template is not None, 'reason': self.reason,
                'score': self.score, 'confirmation_hits': self.hits,
                'required_hits': 3, 'count': self.count,
                'method': 'multiscale_appearance_template'}
