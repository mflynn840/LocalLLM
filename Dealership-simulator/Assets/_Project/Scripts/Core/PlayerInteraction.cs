using UnityEngine;
namespace PineRidge.Core
{
    public class PlayerInteraction : MonoBehaviour
    {
        [SerializeField] private float range = 2.5f;
        private IInteractable currentTarget;

        private void Update()
        {
            currentTarget = FindInteractable();
            if (currentTarget != null && Input.GetKeyDown(KeyCode.E))
                currentTarget.Interact(gameObject);
        }

        private IInteractable FindInteractable()
        {
            var hits = Physics.OverlapSphere(transform.position, range);
            foreach (var hit in hits)
            {
                var inter = hit.GetComponent<IInteractable>();
                if (inter != null && inter.CanInteract(gameObject))
                    return inter;
            }
            return null;
        }
    }
}