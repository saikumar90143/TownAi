"use client";

import { useState, type FormEvent } from "react";
import { Loader2, Plus, Trash2 } from "lucide-react";

import { LocationPickerMap } from "@/components/maps/LocationPickerMap";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { AreaRef } from "@/features/merchant/api";

export interface ServiceAreaDraft {
  areaId: string;
  radiusKm: string;
  notes: string;
}

export interface Step2Values {
  townId: string;
  areaId: string;
  addressLineEn: string;
  landmarkEn: string;
  hasPhysicalPremises: boolean;
  location: { lat: number; lng: number } | null;
  serviceAreas: ServiceAreaDraft[];
}

interface Step2LocationMapProps {
  areas: AreaRef[];
  initialValues: Step2Values;
  saving: boolean;
  onBack: () => void;
  onSave: (values: Step2Values) => Promise<void>;
}

export function Step2LocationMap({
  areas,
  initialValues,
  saving,
  onBack,
  onSave,
}: Step2LocationMapProps) {
  const [values, setValues] = useState<Step2Values>(initialValues);
  const [pinValid, setPinValid] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  function addServiceArea() {
    setValues((p) => ({
      ...p,
      serviceAreas: [...p.serviceAreas, { areaId: "", radiusKm: "5", notes: "" }],
    }));
  }

  function removeServiceArea(idx: number) {
    setValues((p) => ({
      ...p,
      serviceAreas: p.serviceAreas.filter((_, i) => i !== idx),
    }));
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (values.hasPhysicalPremises && !values.location) {
      setError("Please select your business location on the map.");
      return;
    }
    if (values.hasPhysicalPremises && !pinValid) {
      setError("Selected map pin is outside the selected town's operating boundary.");
      return;
    }
    await onSave(values);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Step 2: Business Location &amp; Service Coverage</CardTitle>
        <CardDescription>
          Pin your physical location on the map so nearby residents can find you, and optionally
          define service coverage areas for home-service businesses.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-5">
          <label className="flex items-center gap-2.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm font-medium text-slate-800">
            <input
              type="checkbox"
              checked={values.hasPhysicalPremises}
              onChange={(e) =>
                setValues((p) => ({ ...p, hasPhysicalPremises: e.target.checked }))
              }
              className="h-4 w-4 accent-teal-600"
            />
            Customers visit my physical shop, clinic, or office
          </label>

          <LocationPickerMap
            townId={values.townId}
            value={values.location}
            onChange={(coords) => setValues((p) => ({ ...p, location: coords }))}
            onAddressDetected={({ addressLine, landmark }) => {
              setValues((p) => ({
                ...p,
                addressLineEn: p.addressLineEn || addressLine || "",
                landmarkEn: p.landmarkEn || landmark || "",
              }));
            }}
            onValidationChange={setPinValid}
          />

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Locality / Area
              </label>
              <select
                value={values.areaId}
                onChange={(e) => setValues((p) => ({ ...p, areaId: e.target.value }))}
                className="h-10 w-full rounded-md border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="">Select area...</option>
                {areas.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name_en} {a.pincode ? `(${a.pincode})` : ""}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Nearby Landmark (optional)
              </label>
              <Input
                value={values.landmarkEn}
                onChange={(e) => setValues((p) => ({ ...p, landmarkEn: e.target.value }))}
                placeholder="e.g., Opposite Bus Stand"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-700">
              Street Address (editable)
            </label>
            <Input
              value={values.addressLineEn}
              onChange={(e) => setValues((p) => ({ ...p, addressLineEn: e.target.value }))}
              placeholder="Door No, Building Name, Road"
            />
          </div>

          {/* Service Coverage Areas (especially for home services / delivery) */}
          <div className="space-y-3 rounded-xl border border-slate-200 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-slate-900">
                  Customer Service Coverage Areas (optional)
                </h3>
                <p className="text-xs text-slate-600">
                  For home services or delivery, specify areas and radius you serve beyond your
                  registered location.
                </p>
              </div>
              <Button type="button" variant="outline" size="sm" onClick={addServiceArea}>
                <Plus className="mr-1 h-3.5 w-3.5" /> Add Coverage Area
              </Button>
            </div>

            {values.serviceAreas.map((sa, idx) => (
              <div key={idx} className="grid gap-2 sm:grid-cols-12">
                <select
                  value={sa.areaId}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      serviceAreas: p.serviceAreas.map((item, i) =>
                        i === idx ? { ...item, areaId: e.target.value } : item,
                      ),
                    }))
                  }
                  className="h-9 rounded-md border border-slate-300 bg-white px-2 text-xs sm:col-span-5"
                >
                  <option value="">All areas within radius</option>
                  {areas.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name_en}
                    </option>
                  ))}
                </select>
                <Input
                  type="number"
                  min={1}
                  max={100}
                  step="0.5"
                  value={sa.radiusKm}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      serviceAreas: p.serviceAreas.map((item, i) =>
                        i === idx ? { ...item, radiusKm: e.target.value } : item,
                      ),
                    }))
                  }
                  placeholder="Radius (km)"
                  className="h-9 text-xs sm:col-span-2"
                />
                <Input
                  value={sa.notes}
                  onChange={(e) =>
                    setValues((p) => ({
                      ...p,
                      serviceAreas: p.serviceAreas.map((item, i) =>
                        i === idx ? { ...item, notes: e.target.value } : item,
                      ),
                    }))
                  }
                  placeholder="Notes (e.g., Same-day home visit)"
                  className="h-9 text-xs sm:col-span-4"
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => removeServiceArea(idx)}
                  className="text-red-600 sm:col-span-1"
                  aria-label="Remove coverage area"
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </div>
            ))}
          </div>

          {error && <p className="text-sm font-medium text-red-600">{error}</p>}

          <div className="flex items-center justify-between pt-2">
            <Button type="button" variant="outline" onClick={onBack}>
              Back
            </Button>
            <Button type="submit" disabled={saving}>
              {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
              Save &amp; Continue to Discoverability
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
