"""A tiny stand-in for the SolidWorks COM object model, recording every call."""
from __future__ import annotations


class Recorder:
    def __init__(self, log: list, prefix: str):
        self._log = log
        self._prefix = prefix

    def _rec(self, name, *args):
        self._log.append((f"{self._prefix}.{name}", args))


class FakeFeature(Recorder):
    def __init__(self, log, name, type_name="Extrusion", nxt=None):
        super().__init__(log, name)
        self.Name = name
        self._type = type_name
        self._next = nxt

    def GetTypeName2(self):
        return self._type

    def GetNextFeature(self):
        return self._next

    def Select2(self, append, mark):
        self._rec("Select2", append, mark)
        return True


class FakeSketchManager(Recorder):
    AddToDB = False

    def InsertSketch(self, update):
        self._rec("InsertSketch", update)

    def CreateLine(self, *a):
        self._rec("CreateLine", *a)
        return object()

    def CreateArc(self, *a):
        self._rec("CreateArc", *a)
        return object()

    def Create3PointArc(self, *a):
        self._rec("Create3PointArc", *a)
        return object()

    def CreateCircleByRadius(self, *a):
        self._rec("CreateCircleByRadius", *a)
        return object()

    def CreateCenterLine(self, *a):
        self._rec("CreateCenterLine", *a)
        return object()


class FakeFeatureManager(Recorder):
    def __init__(self, log, fail=()):
        super().__init__(log, "fm")
        self.count = 0
        self.fail = set(fail)

    def _feat(self, kind, args):
        self._rec(kind, *args)
        self.count += 1
        if self.count in self.fail:
            return None
        return FakeFeature(self._log, f"{kind}{self.count}")

    def FeatureExtrusion3(self, *a):
        return self._feat("FeatureExtrusion3", a)

    def FeatureCut4(self, *a):
        return self._feat("FeatureCut4", a)

    def FeatureRevolve2(self, *a):
        return self._feat("FeatureRevolve2", a)

    def InsertRefPlane(self, *a):
        self._rec("InsertRefPlane", *a)
        return FakeFeature(self._log, "Plane1", "RefPlane")

    def CreateDefinition(self, fid):
        self._rec("CreateDefinition", fid)
        return FakeSweepData(self._log)

    def CreateFeature(self, defn):
        return self._feat("CreateFeature", (type(defn).__name__,))

    def InsertCutBlend(self, *a):
        return self._feat("InsertCutBlend", a)


class FakeSweepData(Recorder):
    def __init__(self, log):
        super().__init__(log, "swp")
        self.Profile = None
        self.Path = None
        self.TwistControlType = 0
        self.D1ReverseTwistDir = False

    def SetTwistAngle(self, ang):
        self._rec("SetTwistAngle", ang)


class FakeEquationMgr(Recorder):
    def __init__(self, log):
        super().__init__(log, "eq")
        self.equations = []

    def Add2(self, index, text, solve):
        if solve or text.startswith('"thickness"'):  # mimic real SolidWorks (rev 33) behaviour
            return -1
        self.equations.append(text)
        return len(self.equations) - 1

    def EvaluateAll(self):
        return 0


class FakeMassProperty:
    Volume = 1.5e-5  # m3 → 15000 mm3


class FakeExtension:
    def CreateMassProperty(self):
        return FakeMassProperty()


class FakeDoc(Recorder):
    def __init__(self, log, fail=()):
        super().__init__(log, "doc")
        right = FakeFeature(log, "Right Plane", "RefPlane")
        top = FakeFeature(log, "Top Plane", "RefPlane", right)
        front = FakeFeature(log, "Front Plane", "RefPlane", top)
        self._first = FakeFeature(log, "Origin", "OriginProfileFeature", front)
        self.SketchManager = FakeSketchManager(log, "sk")
        self.FeatureManager = FakeFeatureManager(log, fail)
        self.Extension = FakeExtension()
        self.eq = FakeEquationMgr(log)
        self.saved = []

    def FirstFeature(self):
        return self._first

    def FeatureByPositionReverse(self, idx):
        return FakeFeature(self._log, f"Sketch{idx + 1}", "ProfileFeature")

    def ClearSelection2(self, all_):
        self._rec("ClearSelection2", all_)

    def ForceRebuild3(self, top):
        self._rec("ForceRebuild3", top)

    def GetEquationMgr(self):
        return self.eq

    def GetPartBox(self, flag):
        return (0, 0, 0, 0.1, 0.05, 0.01)

    def SaveAs3(self, path, version, options):
        self.saved.append(path)
        return 0


class FakeSldWorks(Recorder):
    def __init__(self, fail=()):
        self.log: list = []
        super().__init__(self.log, "app")
        self.doc = FakeDoc(self.log, fail)

    def GetUserPreferenceStringValue(self, key):
        return "C:/templates/Part.prtdot"

    def NewDocument(self, template, *a):
        self._rec("NewDocument", template, *a)
        return self.doc

    def calls(self, name):
        return [args for n, args in self.log if n.endswith(name)]
