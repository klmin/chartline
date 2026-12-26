/** 켜고 끄는 항목 묶음. 단추처럼 보이는 체크 상자다 */
export function Chips<K extends string>({
  legend,
  items,
  checked,
  onToggle,
}: {
  legend: string;
  items: readonly { key: K; label: string }[];
  checked: Readonly<Record<K, boolean>>;
  onToggle: (key: K, on: boolean) => void;
}) {
  return (
    <fieldset className="chips">
      <legend>{legend}</legend>
      {items.map(({ key, label }) => (
        <label key={key}>
          <input
            type="checkbox"
            checked={checked[key]}
            onChange={(e) => onToggle(key, e.target.checked)}
          />
          {label}
        </label>
      ))}
    </fieldset>
  );
}
